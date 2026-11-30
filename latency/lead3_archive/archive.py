"""Extract selected market events in receive order from pinned, verified archive files."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from latency.book_gate.hours import select_pair
from latency.book_gate.frames import token, venue_ms
from latency.book_gate.preflight import DATASET
from .net import protect, ARCHIVE_REVISION

ROOT = f"https://huggingface.co/datasets/{DATASET}/resolve/{ARCHIVE_REVISION}/v3.1"

HOUR = 3_600_000
KEEP = {"book", "price_change", "best_bid_ask", "market_resolved"}


def hour_label(stamp):
    return datetime.fromtimestamp(stamp / 1000, UTC).strftime("%Y-%m-%dT%H")


class Archive:
    def __init__(self, reader, update=lambda **kw: None):
        self.reader = reader
        self.update = update
        self.maps = {}

    def manifest(self, hour):
        base = f"{ROOT}/{hour[:10]}/{hour[11:]}"
        payload = self.reader.fetch(f"{base}/{hour}.manifest.json", 4_000_000)
        doc = json.loads(payload)
        if doc["hour"] != hour.replace("T", "/") or doc["layout_check"] != "PASS":
            raise ValueError("unverified layout or wrong archive hour")
        return base, doc, sha256(payload).hexdigest()

    def parquet(self, url, cap, checksum):
        payload = self.reader.fetch(url, cap)
        if sha256(payload).hexdigest() != checksum:
            raise ValueError("archive object failed checksum")
        return pq.ParquetFile(pa.BufferReader(payload))

    def canonical(self, doc, ids):
        spec = doc["canonical_token_map"]
        digest = spec["sha256"]
        if digest not in self.maps:
            obj = spec["object"]
            if not obj.startswith("v3.1/maps/canonical-tokens-") or ".." in obj:
                raise ValueError("unexpected canonical map")
            url = f"{ROOT.removesuffix('/v3.1')}/{obj}"
            self.reader.fetch(url, 1, (0, 0, None))
            size = self.reader.range_total
            if not 8 < size <= 2_000_000_000:
                raise ValueError("invalid canonical map size")
            for old, view in self.maps.values():
                view.close()
                old.close()
            self.maps.clear()
            data = tempfile.TemporaryFile()
            hashobj = sha256()
            try:
                for start in range(0, size, 8 * 1024 * 1024):
                    end = min(size, start + 8 * 1024 * 1024)
                    chunk = self.reader.fetch(url, end - start, (start, end - 1, size))
                    hashobj.update(chunk)
                    data.write(chunk)
                if hashobj.hexdigest() != digest:
                    raise ValueError("canonical map checksum mismatch")
                data.seek(0)
                self.maps[digest] = (data, pq.ParquetFile(data))
            except BaseException:
                data.close()
                raise
        _, parquet = self.maps[digest]
        picked = []
        values = ids.to_pylist()
        for i in range(parquet.num_row_groups):
            stat = parquet.metadata.row_group(i).column(0).statistics
            if (
                stat
                and stat.has_min_max
                and all(k < stat.min_raw or k > stat.max_raw for k in values)
            ):
                continue
            markets = parquet.read_row_group(i, columns=["market"], use_threads=False)[
                "market"
            ]
            ix = pc.indices_nonzero(pc.is_in(markets, value_set=ids))
            if len(ix):
                picked.extend(
                    parquet.read_row_group(
                        i,
                        columns=["market", "canonical_token", "complement_token"],
                        use_threads=False,
                    )
                    .take(ix)
                    .to_pylist()
                )
        pairs = {
            r["market"]: (token(r["canonical_token"]), token(r["complement_token"]))
            for r in picked
        }
        if len(pairs) != len(picked):
            raise ValueError("duplicate canonical pair")
        return pairs

    def openings(self, base, doc, stamp, ids, pairs, by_id, events):
        opening = [d for d in doc["files"] if d["role"] == "opening_state"]
        if len(opening) != 1:
            raise ValueError("missing opening_state file")
        desc = opening[0]
        self.update(
            archive_hour=hour_label(stamp),
            file=desc["file"],
            bytes=self.reader.bytes,
            requests=self.reader.requests,
        )
        cols = [
            "market",
            "asset_id",
            "bids",
            "asks",
            "book_as_of",
            "book_source",
            "derived",
        ]
        with self.parquet(
            base + "/" + desc["file"], desc["size"], desc["sha256"]
        ) as file:
            for i in range(file.num_row_groups):
                protect()
                ids_here = file.read_row_group(
                    i, columns=["market"], use_threads=False
                )["market"]
                ix = pc.indices_nonzero(pc.is_in(ids_here, value_set=ids))
                if not len(ix):
                    continue
                picked = file.read_row_group(i, columns=cols, use_threads=False).take(
                    ix
                )
                for row in picked.to_pylist():
                    cid = row["market"]
                    if cid not in pairs or token(row["asset_id"]) != pairs[cid][0]:
                        continue
                    # Published opening_state uses *venue* time and can include
                    # current-hour receptions. Only a carried depth with no such
                    # inputs can seed the receipt-clock book at the boundary.
                    rows = events.setdefault(cid, [])
                    touches = any(
                        not r.get("complementary")
                        and r["event_type"] in ("book", "price_change")
                        and venue_ms(r["timestamp"]) <= stamp
                        for r in rows
                    )
                    as_of = (
                        venue_ms(row["book_as_of"])
                        if row["book_as_of"] is not None
                        else None
                    )
                    rows.append(
                        dict(
                            event_type="opening",
                            received_ms=stamp,
                            sequence=-2,
                            row_ordinal=-2,
                            bids=row["bids"],
                            asks=row["asks"],
                            venue_as_of_ms=as_of,
                            source=row["book_source"],
                            safe=not touches
                            and not row["derived"]
                            and as_of is not None
                            and as_of < stamp,
                        )
                    )
        return desc["sha256"]

    def hour(self, stamp, markets):
        label = hour_label(stamp)
        base, doc, sig = self.manifest(label)
        ids = pa.array(
            [bytes.fromhex(m["condition_id"][2:]) for m in markets], type=pa.binary(32)
        )
        shards = {d["file"]: d for d in doc["files"] if d["category"] == "crypto"}
        lean_files = [d for d in shards.values() if d["role"] == "lean"]
        if not lean_files:
            raise ValueError("missing crypto lean file")
        result = {}
        for desc in lean_files:
            name = desc["file"]
            if Path(name).name != name:
                raise ValueError("unsafe file name")
            self.update(
                archive_hour=label,
                file=name,
                bytes=self.reader.bytes,
                requests=self.reader.requests,
            )
            with self.parquet(base + "/" + name, desc["size"], desc["sha256"]) as lean:
                groups = []
                for i in range(lean.num_row_groups):
                    protect()
                    rows = lean.read_row_group(
                        i, columns=["market", "event_type"], use_threads=False
                    )
                    mask = pc.and_(
                        pc.is_in(rows["market"], value_set=ids),
                        pc.is_in(rows["event_type"], value_set=pa.array(sorted(KEEP))),
                    )
                    ix = pc.indices_nonzero(mask)
                    if len(ix):
                        groups.append((i, ix))
                if not groups:
                    continue
                prov = shards[name.removesuffix(".parquet") + ".provenance.parquet"]
                with self.parquet(
                    base + "/" + prov["file"], prov["size"], prov["sha256"]
                ) as provenance:
                    for g in groups:
                        batch = select_pair(lean, provenance, [g])[0]
                        group, ix = g
                        mirrored = lean.read_row_group(
                            group, columns=["mirror_dropped"], use_threads=False
                        )["mirror_dropped"].take(ix)
                        batch = batch.append_column("mirror_dropped", mirrored)
                        for row in batch.to_pylist():
                            cid = row["market"]
                            when = row["received_ms"]
                            if not stamp <= when < stamp + HOUR:
                                # Partitions are receipt-clock hours. Cross-hour rows cannot merely
                                # be sorted within this one hour and treated as complete coverage.
                                raise ValueError(
                                    "receipt outside selected archive partition"
                                )
                            result.setdefault(cid, []).append(row)
        pairs = self.canonical(doc, ids)
        by_id = {bytes.fromhex(m["condition_id"][2:]): m for m in markets}
        for cid, pair in pairs.items():
            if set(pair) != set(by_id[cid]["tokens"]):
                raise ValueError("Gamma and archive token pair disagree")
        unmirrored = {}
        for cid, rows in result.items():
            if cid not in pairs:
                raise ValueError("canonical token missing for observed market")
            primary, other = pairs[cid]
            unmirrored[cid] = sum(
                row["event_type"] != "market_resolved"
                and token(row["asset_id"]) == other
                for row in rows
            )
            for row in rows:
                if row["event_type"] != "market_resolved":
                    aid = token(row["asset_id"])
                    if aid not in (primary, other):
                        raise ValueError("unexpected token for market")
                    row["complementary"] = aid == other
        opening_sha = self.openings(base, doc, stamp, ids, pairs, by_id, result)
        info = dict(
            noncanonical_depth_or_bbo_rows=sum(unmirrored.values()),
            opening_sha256=opening_sha,
            hour=label,
            generation=doc["generation"],
            manifest_sha256=sig,
            canonical_sha256=doc["canonical_token_map"]["sha256"],
            files=[d["file"] for d in lean_files],
        )
        return result, pairs, info
