"""Audit standalone best_bid_ask rows against the stored, hash-checked DOGE books."""

from datetime import datetime, UTC
import gzip
from hashlib import sha256
import json
from pathlib import Path
from decimal import Decimal
import pyarrow as pa
import pyarrow.compute as pc

from latency.book_gate.frames import token
from latency.book_gate.part_b_net import Reader
from latency.run import write_json
from .stale_parts import SmallRanges
from .stale_scan import API, OUT, WEB, directory, read, utc

CID = "0x342d2adce80ee3e0086888709fbc87770cdee7b7eab8d21d2337320840256b91"
SOURCE = Path(__file__).resolve().parents[1] / "lead3_archive"


def stored():
    public = read(SOURCE / "independent-aug18-19.json")["dates"][0]
    m = next(m for m in public["markets"] if m["condition_id"] == CID)
    sealed = OUT.parents[1] / "lead3-archive" / "days"
    receipt = sealed / (public["day"] + ".json")
    if sha256(receipt.read_bytes()).hexdigest() != public["receipt_sha256"]:
        raise ValueError("daily receipt differs from public fingerprint")
    path = sealed / (public["day"] + ".decisions.jsonl.gz")
    if sha256(path.read_bytes()).hexdigest() != public["decisions_sha256"]:
        raise ValueError("decision archive differs from published fingerprint")
    with gzip.open(path, "rt") as stream:
        for line in stream:
            item = json.loads(line)
            if item["market"]["condition_id"] == CID:
                break
        else:
            raise ValueError("missing DOGE archive decisions")
    labels = dict(
        zip(item["market"]["tokens"], item["market"]["outcomes"], strict=True)
    )
    if labels.get(m["canonical"]) != "Up":
        raise ValueError("saved canonical asset is not the market's Up token")
    decisions = [x for x in item["grids"][0]["rows"] if isinstance(x, dict)]
    if any(labels.get(d["token"]) != "Down" for d in decisions):
        raise ValueError("saved DOGE decision side changed")
    if [r["t_d"] for r in decisions] != [r["t_d"] for r in m["decisions"]]:
        raise ValueError("receipt and public decision times differ")
    return m, decisions, read(receipt)["sealed_hours"]


def archive_rows(hour, frozen, reader):
    root = WEB + "/" + directory(hour) + "/"
    doc_raw = reader.fetch(root + hour + ".manifest.json", 4_000_000)
    if sha256(doc_raw).hexdigest() != frozen["manifest_sha256"]:
        raise ValueError("manifest differs from the sealed day")
    doc = json.loads(doc_raw)
    tree = {
        x["path"].split("/")[-1]: x
        for x in json.loads(
            reader.fetch(API + "/" + directory(hour) + "?limit=1000", 4_000_000)
        )
    }
    items = {f["file"]: f for f in doc["files"] if f["category"] == "crypto"}

    def remote(f):
        node = tree[f["file"]]
        if f["sha256"] != node["lfs"]["oid"] or f["size"] != node["size"]:
            raise ValueError("published object identity differs")
        return SmallRanges(reader, root + f["file"], f["size"])

    rows = []
    cid = bytes.fromhex(CID[2:])
    for name in frozen["files"]:
        lean = remote(items[name])
        pv = items[name.removesuffix(".parquet") + ".provenance.parquet"]
        provenance = None
        for g in range(lean.meta.num_row_groups):
            stat = lean.limits(g)["market"]
            if stat and stat.has_min_max and not stat.min_raw <= cid <= stat.max_raw:
                continue
            market = lean.group(g, ["market"])["market"]
            ix = pc.indices_nonzero(pc.equal(market, pa.scalar(cid, market.type)))
            if not len(ix):
                continue
            fields = [
                "event_type",
                "asset_id",
                "timestamp",
                "recv_lag_ms",
                "row_ordinal",
                "mirror_dropped",
            ]
            columns = {k: lean.group(g, [k])[k].take(ix) for k in fields}
            kinds = columns["event_type"].to_pylist()
            if "best_bid_ask" in kinds:
                for k in ("best_bid", "best_ask"):
                    columns[k] = lean.group(g, [k])[k].take(ix)
            if provenance is None:
                provenance = remote(pv)
            if (
                lean.meta.num_row_groups != provenance.meta.num_row_groups
                or len(market) != provenance.meta.row_group(g).num_rows
            ):
                raise ValueError("provenance partition differs")
            seq = provenance.group(g, ["row_ordinal", "sequence"]).take(ix)
            if not seq["row_ordinal"].equals(columns["row_ordinal"]):
                raise ValueError("provenance ordinals differ")
            columns["sequence"] = seq["sequence"]
            columns["received"] = pc.add(
                pc.cast(columns["timestamp"], pa.int64()), columns["recv_lag_ms"]
            )
            for r in pa.table(columns).to_pylist():
                if r["event_type"] in {"book", "price_change", "best_bid_ask"}:
                    bbo = tuple(r.get(k) for k in ("best_bid", "best_ask"))
                    rows.append(
                        (
                            r["received"],
                            r["sequence"],
                            r["row_ordinal"],
                            token(r["asset_id"]),
                            r["event_type"],
                            r["mirror_dropped"],
                            bbo,
                        )
                    )
    return sorted(rows)


def audit(m, decisions, rows):
    canonical = m["canonical"]
    opposite = decisions[0]["token"]
    native = False
    official = {}
    depth_update = {}
    first = {}
    output = []
    i = 0
    for d in decisions:
        for when in (d["t_d"], d["t_d"] + 2000):
            while i < len(rows) and rows[i][0] <= when:
                t, seq, ordinal, asset, kind, dropped, bbo = rows[i]
                i += 1
                if asset not in (canonical, opposite):
                    raise ValueError("unexpected asset")
                native |= asset == opposite
                if kind == "best_bid_ask":
                    p = tuple(None if x is None else str(x) for x in bbo)
                    official[asset] = dict(
                        pair=p,
                        received_ms=t,
                        sequence=seq,
                        ordinal=ordinal,
                        source="native",
                    )
                    if dropped and native and asset == canonical:
                        mir = tuple(
                            None if x is None else str(1 - x) for x in reversed(bbo)
                        )
                        official[opposite] = dict(
                            pair=mir,
                            received_ms=t,
                            sequence=seq,
                            ordinal=ordinal,
                            source="publisher_mirror",
                        )
                else:
                    first.setdefault(asset, [kind, t])
                    depth_update[asset] = [kind, t]
                    if dropped and native and asset == canonical:
                        depth_update[opposite] = [kind, t]
            sample = dict(
                utc=datetime.fromtimestamp(when / 1000, UTC).isoformat(),
                event="signal" if when == d["t_d"] else "arrival",
                tokens={},
            )
            for name, asset in (("Up", canonical), ("Down", opposite)):
                row = dict(
                    standalone=official.get(asset),
                    last_depth_update=depth_update.get(asset),
                )
                if when == d["t_d"]:
                    b = d["books"][asset]
                    top = [b[s][0][0] if b[s] else None for s in ("bids", "asks")]
                    row["saved_depth"] = top
                    if asset in official and all(
                        x is not None for x in [*top, *official[asset]["pair"]]
                    ):
                        row["equal"] = list(map(Decimal, top)) == list(
                            map(Decimal, official[asset]["pair"])
                        )
                sample["tokens"][name] = row
            sample["decision"] = {
                k: d.get(k) for k in ("limit", "status", "shares", "available_shares")
            }
            output.append(sample)
    return dict(
        checked=utc(),
        condition_id=CID,
        first_depth_updates=first,
        points=output,
        rows=len(rows),
    )


def main():
    m, decisions, frozen = stored()
    reader = Reader("c11-doge")
    rows = []
    for h in ("2026-08-18T15", "2026-08-18T14"):
        chunk = archive_rows(h, next(row for row in frozen if row["hour"] == h), reader)
        rows += chunk
        doc = audit(m, decisions, sorted(rows))
        doc.update(
            source_hours=sorted(set(t[:13] for t in [h, "2026-08-18T15"])),
            requests=reader.requests,
            bytes=reader.bytes,
            pinned_manifests=[
                r["manifest_sha256"]
                for r in frozen
                if r["hour"] in [h, "2026-08-18T15"]
            ],
        )
        write_json(OUT / "doge-bbo.json", doc)
        print(h, len(chunk), reader.bytes, flush=True)


if __name__ == "__main__":
    main()
