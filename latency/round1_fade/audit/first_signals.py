"""Read only authenticated, already received Parquet ranges for the first soccer fade signals."""

import argparse
import gzip
import sqlite3
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import engine, extract, source, ranges
from ..catalog import read_manifest, resolved

HOUR = "2026-10-21T20"
ORIGINAL = "fc264e1787d170cba41cb2afb27edfa77c2d7a29bfd6b37935645f20cf01ae82"


class LocalEvidence:
    def __init__(self, root, hour):
        self.root = root
        self.wire = self
        self.spans = defaultdict(list)
        evidence = root / "evidence" / hour["provenance"]["range_receipt"]
        self.raw = sorted(
            {tuple(json.loads(line)) for line in evidence.read_text().splitlines()}
        )
        if (
            sha256(json.dumps(self.raw).encode()).hexdigest()
            != hour["provenance"]["range_manifest_sha256"]
        ):
            raise ValueError("unexpected range manifest")
        for sha, lo, hi, digest in self.raw:
            self.spans[sha].append((lo, hi, digest))
        self.used = set()

    def update(self, **kwargs):
        pass

    def get(self, url, *args):
        if len(args) != 4:
            raise ValueError("network/object access is disabled")
        sha, size, lo, hi = args
        output = []
        for a, b, digest in self.spans[sha]:
            if a > lo or b <= lo:
                continue
            key = sha256(f"{sha}/{size}/{a}/{b}".encode()).hexdigest()
            data = (self.root / "ranges" / (key + ".range")).read_bytes()
            if (
                len(data) != 64 + b - a
                or data[:64].decode() != digest
                or sha256(data[64:]).hexdigest() != digest
            ):
                raise ValueError("range checksum mismatch")
            self.used.add((sha, a, b, digest))
            end = min(hi, b)
            output.append(data[64 + lo - a : 64 + end - a])
            lo = end
            if lo == hi:
                return b"".join(output)
        raise ValueError(f"unobserved range {sha}/{lo}/{hi}")


def audit(root):
    path = root / "hours" / (HOUR + ".json")
    archived = root / "diagnostics" / "first-signals-v1" / path.name
    original_path = archived if archived.is_file() else path
    original = json.loads(original_path.read_bytes())
    if sha256(original_path.read_bytes()).hexdigest() != ORIGINAL:
        raise ValueError("unexpected original sealed archive")

    combined = [
        dict(r, sample=s)
        for s, k in (("OOS", "events"), ("IS", "in_sample_events"))
        for r in original[k]
    ]
    mk, _ = read_manifest(root / "catalog", include_in_sample=True)
    targets = {r["market_id"]: mk[r["market_id"]] for r in combined}
    uri = (root / "catalog/gamma.sqlite").resolve().as_uri() + "?mode=ro"
    gamma = sqlite3.connect(uri, uri=True)
    try:
        for cid, m in targets.items():
            raw = gamma.execute(
                "SELECT payload FROM markets WHERE cid=?", (cid,)
            ).fetchone()
            m["winner"], why = resolved(json.loads(raw[0]), m)
            if why != "verified_closed_binary" or any(
                x["winner"] != m["winner"] for x in combined if x["market_id"] == cid
            ):
                raise ValueError("cached official outcome differs")
    finally:
        gamma.close()
    times = defaultdict(set)
    for r in combined:
        times[r["market_id"]].update(
            [r["t0_ms"] + (r["delay_s"] + 1) * 1000, r["t0_ms"] + 600000]
        )
    cache = LocalEvidence(root, original)
    tags = original["provenance"]["candidate_prefix_horizon"]
    proofs = {
        h: json.loads((root / "manifests" / (h + ".json")).read_bytes()) for h in tags
    }
    for tag, proof in proofs.items():
        if (
            proof["manifest_sha256"] != original["provenance"]["manifests"][tag]
            or [[f["file"], f["sha256"]] for f in proof["files"]]
            != original["provenance"]["files"][tag]
        ):
            raise ValueError("archive partition fingerprint differs")
    # Verify even the selection/index ranges which a targeted replay need not open.
    sizes = {
        f["sha256"]: f["size"] for proof in proofs.values() for f in proof["files"]
    }
    for digest, lo, hi, _ in cache.raw:
        cache.get(None, digest, sizes[digest], lo, hi)
    cache.used.clear()
    center = extract.milliseconds(HOUR)
    opening_file = next(
        f for f in proofs[HOUR]["files"] if f["role"] == "opening_state"
    )
    openings = ranges.open_part(cache, HOUR, opening_file)
    ids = extract.pa.array(
        [bytes.fromhex(cid[2:]) for cid in targets], type=extract.pa.binary(32)
    )
    physical = defaultdict(list)
    for batch in openings.iter_batches(
        columns=[
            "market",
            "asset_id",
            "derived",
            "book_source",
            "book_as_of",
            "bba_as_of",
        ],
        batch_size=4096,
        use_threads=False,
    ):
        block = extract.pa.Table.from_batches([batch])
        for item in block.filter(extract.ar_filter(block, "market", ids)).to_pylist():
            cid = "0x" + item["market"].hex()
            token = str(int.from_bytes(item["asset_id"], "big"))
            physical[cid].append(
                dict(
                    token_index=targets[cid]["tokens"].index(token),
                    derived=item["derived"],
                    book_source=item["book_source"],
                    book_asof_ms=extract.venue_ms(item["book_as_of"])
                    if item["book_as_of"]
                    else None,
                    bbo_asof_ms=extract.venue_ms(item["bba_as_of"])
                    if item["bba_as_of"]
                    else None,
                )
            )
    source.disk(root, 850_000_000)
    with TemporaryDirectory(
        dir=root / "diagnostics", prefix="offline-first-signals-"
    ) as work:
        db = extract.spool(Path(work) / "selected.sqlite")
        for tag in tags:
            extract.extract(
                Path(work), cache, db, tag, proofs[tag], targets, "depth", center
            )
            extract.extract(
                Path(work), cache, db, tag, proofs[tag], targets, "prints", center
            )
            extract.extract(
                Path(work), cache, db, tag, proofs[tag], targets, "resolution", center
            )
        for tag in tags[1:]:
            start = extract.milliseconds(tag)
            chosen = {
                cid: m
                for cid, m in targets.items()
                if any(start <= q < start + engine.HOUR for q in times[cid])
            }
            if chosen:
                extract.extract(
                    Path(work), cache, db, tag, proofs[tag], chosen, "opening", center
                )
        outputs = []
        for cid in sorted(targets):
            parts = [extract.events(db, tag, cid) for tag in tags]
            bytoken = {
                i: [
                    r
                    for p in parts
                    for r in p["rows"]
                    if r["token"] == i
                    and r["kind"] in {"book", "price_change", "best_bid_ask"}
                ]
                for i in [0, 1]
            }
            corrected = engine.assess(
                targets[cid],
                parts,
                center,
                collected_until=center + engine.HOUR + 800_000,
            )
            old = [r for r in combined if r["market_id"] == cid]
            keys = (
                "market_id",
                "t0_ms",
                "delay_s",
                "stake_usd",
                "side",
                "winner",
                "level",
                "extreme",
                "confirmation_ms",
                "alive",
                "entry_attempted",
            )
            if sorted(tuple(r[k] for k in keys) for r in corrected) != sorted(
                tuple(r[k] for k in keys) for r in old
            ):
                raise ValueError(
                    "independent event discovery differs from original seal"
                )
            decisions = []
            for r in combined:
                if r["market_id"] != cid or r["stake_usd"] != 50:
                    continue
                cuts = []
                for phase, q in (
                    ("entry", r["t0_ms"] + (r["delay_s"] + 1) * 1000),
                    ("exit", r["t0_ms"] + 600000),
                ):
                    part = max(
                        (p for p in parts if p["hour_start"] <= q),
                        key=lambda p: p["hour_start"],
                    )
                    legs = []
                    for i, events in bytoken.items():
                        seed = part["opening"].get(i)
                        visible = [x for x in events if x["rt"] <= q]
                        first = min(
                            (x["rt"] for x in events if x["kind"] == "book"),
                            default=None,
                        )
                        depth, quote = engine.book_at(events, seed, q)
                        legs.append(
                            dict(
                                token_index=i,
                                first_snapshot_received_ms=first,
                                snapshot_delta_to_t0_ms=first - r["t0_ms"]
                                if first
                                else None,
                                snapshot_delta_to_cutoff_ms=first - q
                                if first
                                else None,
                                visible=dict(Counter(x["kind"] for x in visible)),
                                current_hour_visible=dict(
                                    Counter(
                                        x["kind"]
                                        for x in visible
                                        if x["rt"] >= part["hour_start"]
                                    )
                                ),
                                opening_depth_asof=seed.get("depth_asof")
                                if seed
                                else None,
                                opening_bbo_asof=seed.get("bbo_asof") if seed else None,
                                opening_row=seed is not None,
                                best_depth=[
                                    max(depth[0], default=0),
                                    min(depth[1], default=1),
                                ]
                                if depth is not None
                                else None,
                                bbo=quote,
                            )
                        )
                    chosen, reason = engine.select_stored(
                        part, engine.book_activity(part), q
                    )
                    full = [
                        sum(
                            x["kind"] == "price_change" and x["token"] == i
                            for x in part["rows"]
                        )
                        for i in (0, 1)
                    ]
                    cuts.append(
                        dict(
                            phase=phase,
                            cutoff_ms=q,
                            legs=legs,
                            selected_token=chosen,
                            selection=reason,
                            partition_price_changes=full,
                        )
                    )
                decisions.append(
                    dict(
                        t0_ms=r["t0_ms"],
                        delay_s=r["delay_s"],
                        side=r["side"],
                        winner=r["winner"],
                        sample=r["sample"],
                        published_reason=r["reason"],
                        cuts=cuts,
                    )
                )
            outputs.append(
                dict(
                    cid=cid,
                    tokens=targets[cid]["tokens"],
                    corrected_orders=corrected,
                    central_opening_rows=sorted(
                        physical[cid], key=lambda a: a["token_index"]
                    ),
                    first_central_snapshot_ms=[
                        min(
                            (
                                r["rt"]
                                for r in parts[1]["rows"]
                                if r["kind"] == "book" and r["token"] == i
                            ),
                            default=None,
                        )
                        for i in (0, 1)
                    ],
                    match_id=targets[cid]["match_id"],
                    by_partition={
                        tag: {
                            str(i): dict(
                                Counter(x["kind"] for x in p["rows"] if x["token"] == i)
                            )
                            for i in (0, 1)
                        }
                        for p, tag in zip(parts, tags)
                    },
                    decisions=decisions,
                )
            )
        db.close()
    return dict(
        hour=HOUR,
        original_seal_sha256=sha256(original_path.read_bytes()).hexdigest(),
        provenance=original["provenance"],
        catalog_sha256=original["catalog_sha256"],
        audited_markets=outputs,
        read_range_count=len(cache.used),
        raw_receipt_count=len(cache.raw),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=source.ROOT)
    parser.add_argument(
        "--output",
        type=Path,
        help="write the canonical gzip receipt instead of printing JSON",
    )
    options = parser.parse_args()
    output = audit(options.root)
    if options.output:
        raw = (
            json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        ).encode()
        with (
            options.output.open("wb") as f,
            gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as zipped,
        ):
            zipped.write(raw)
        print(sha256(raw).hexdigest(), "SHA256 uncompressed receipt")
    else:
        print(json.dumps(output, indent=2, sort_keys=True))
