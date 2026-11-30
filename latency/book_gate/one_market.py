"""Read one historical NHL market into RAM through indexed HTTP ranges and score it."""

import argparse
from bisect import bisect_left
from collections import Counter
from datetime import datetime
from io import BytesIO, RawIOBase
import fcntl
import os
import json
from pathlib import Path
import struct
from urllib.parse import urlencode

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .state import LATEST, update
from .frames import canonical_asset, receive_key, replay_selected_market, token
from .preflight import DATASET, REVISION, ROOT, Reader

MANIFEST = Path(__file__).with_name("gate_metadata.json")
FIELDS = (
    "market",
    "asset_id",
    "event_type",
    "timestamp",
    "recv_lag_ms",
    "row_ordinal",
    "bids",
    "asks",
    "best_bid",
    "best_ask",
    "side",
    "price",
    "size",
    "winning_asset_id",
)


class Budget(Reader):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit
        self.bytes_read = 0

    def fetch(self, url, limit, byte_range=None):
        if self.bytes_read + limit > self.limit:
            raise ValueError("network byte budget reached; no complete market result")
        data = super().fetch(url, limit, byte_range)
        self.bytes_read += len(data)
        return data


class Window(RawIOBase):
    """Expose an in-memory column range at its original offsets."""

    def __init__(self, size, start, data):
        self.size, self.start, self.data, self.pos = size, start, data, 0

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def readable(self):
        return True

    def seekable(self):
        return True

    def read(self, amount=-1):
        if amount < 0:
            amount = self.size - self.pos
        index = self.pos - self.start
        if index < 0 or index + amount > len(self.data):
            raise OSError("reader requested data outside selected column range")
        self.pos += amount
        return self.data[index : index + amount]


class Remote:
    def __init__(self, reader, url, size):
        self.reader, self.url, self.size = reader, url, size
        tail = self.get(size - 8, size)
        n, magic = struct.unpack("<I4s", tail)
        if magic != b"PAR1" or not 0 < n < 8_000_000:
            raise ValueError("invalid Parquet footer")
        self.meta = pq.ParquetFile(
            BytesIO(b"PAR1" + self.get(size - 8 - n, size - 8) + tail)
        ).metadata

    def get(self, lo, hi):
        return self.reader.fetch(self.url, hi - lo, (lo, hi - 1, self.size))

    def group(self, index, fields):
        group = self.meta.row_group(index)
        cols = [
            group.column(i)
            for i in range(group.num_columns)
            if group.column(i).path_in_schema.split(".")[0] in fields
        ]
        if not cols:
            raise ValueError("no matching columns")
        spans = [
            (
                c.dictionary_page_offset
                if c.has_dictionary_page
                else c.data_page_offset,
                c.total_compressed_size,
            )
            for c in cols
        ]
        a, z = min(lo for lo, _ in spans), max(lo + n for lo, n in spans)
        data = self.get(a, z)
        with pq.ParquetFile(Window(self.size, a, data), metadata=self.meta) as file:
            return file.read_row_group(index, columns=list(fields), use_threads=False)

    def limits(self, index):
        group = self.meta.row_group(index)
        return {
            group.column(i).path_in_schema: group.column(i).statistics
            for i in range(group.num_columns)
        }


def might(stats, value):
    return (
        value is None
        or not stats
        or not stats.has_min_max
        or stats.min <= value <= stats.max
    )


def market_metadata(slug, reader):
    url = "https://gamma-api.polymarket.com/markets?" + urlencode(
        dict(slug=slug, closed="true")
    )
    response = json.loads(reader.fetch(url, 500000))
    if len(response) != 1:
        raise ValueError("expected exactly one Gamma market")
    raw = response[0]
    if (
        raw["slug"] != slug
        or not slug.startswith("nhl-")
        or raw.get("sportsMarketType") != "moneyline"
    ):
        raise ValueError("not an NHL match moneyline")
    return dict(
        tokens=json.loads(raw["clobTokenIds"]),
        start_ms=int(datetime.fromisoformat(raw["gameStartTime"]).timestamp() * 1000),
        qualifying=True,
        market_id=raw["id"],
        game_id=raw["events"][0].get("gameId") or raw["events"][0]["id"],
        fee_rate=(raw.get("feeSchedule") or {}).get("rate"),
        delay_s=raw.get("secondsDelay"),
    ), bytes.fromhex(raw["conditionId"][2:])


def measure(slug, hour, limit):
    reader = Budget(limit)
    metas = json.loads(MANIFEST.read_text())
    h = next(e for e in metas["hours"] if e["hour"] == hour)
    meta, cid = market_metadata(slug, reader)
    folder = f"{hour[:10]}/{hour[11:]}"
    root = f"{ROOT}/{folder}/"
    tree = json.loads(
        reader.fetch(
            f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}/v3.1/{folder}",
            1_000_000,
        )
    )
    objects = {item["path"].split("/")[-1]: item for item in tree}
    index_name = hour + ".x_market_index." + h["generation"][:8] + ".parquet"
    matching = objects.get(index_name)
    if matching:
        index = Remote(reader, root + index_name, matching["size"])
        if json.loads(index.meta.metadata[b"manifest_sha256"]) != h["manifest_sha256"]:
            raise ValueError("market index was built from another manifest")
        matches = []
        for g in range(index.meta.num_row_groups):
            table = index.group(g, ["market", "files", "sub_tag", "rows"])
            matches.extend(
                table.filter(pc.equal(table["market"], pa.scalar(cid))).to_pylist()
            )
        if len(matches) != 1:
            raise ValueError("market absent or repeated in the hour index")
        match = matches[0]
    else:
        # An older-generation index can omit markets. Scan the condition column itself.
        match = dict(
            files=[f["file"] for f in h["files"] if f["role"] == "lean"],
            sub_tag=None,
            rows=None,
        )
    lookup = {f["file"]: f for f in h["files"]}
    for name, desc in lookup.items():
        obj = objects[name]
        if obj["size"] != desc["size"] or obj["lfs"]["oid"] != desc["sha256"]:
            raise ValueError("mirror object does not match the pinned manifest")
    rows = []
    matched = 0
    for name in match["files"]:
        if name not in lookup or lookup[name]["role"] != "lean":
            raise ValueError("unexpected data file")
        src = Remote(reader, root + name, lookup[name]["size"])
        part = []
        for g in range(src.meta.num_row_groups):
            stats = src.limits(g)
            if not (
                might(stats.get("market"), cid)
                and might(stats.get("sub_tag"), match["sub_tag"])
            ):
                continue
            group = src.group(g, ["market"])
            mask = pc.equal(group["market"], pa.scalar(cid))
            if not pc.any(mask).as_py():
                continue
            matched += pc.sum(pc.cast(mask, pa.int64())).as_py()
            part.extend(src.group(g, FIELDS).filter(mask).to_pylist())
        keys = sorted(r["row_ordinal"] for r in part)
        seq = {}
        if keys:
            pn = name.removesuffix(".parquet") + ".provenance.parquet"
            prov = Remote(reader, root + pn, lookup[pn]["size"])
            for g in range(prov.meta.num_row_groups):
                stats = prov.limits(g)["row_ordinal"]
                if stats and stats.has_min_max:
                    i = bisect_left(keys, stats.min)
                    if i == len(keys) or keys[i] > stats.max:
                        continue
                data = prov.group(g, ["row_ordinal", "sequence"])
                selected = data.filter(
                    pc.is_in(data["row_ordinal"], value_set=pa.array(keys, pa.int64()))
                )
                seq.update(
                    zip(
                        selected["row_ordinal"].to_pylist(),
                        selected["sequence"].to_pylist(),
                    )
                )
        for row in part:
            row["sequence"] = seq[row["row_ordinal"]]
        rows.extend(part)
    if (
        len(rows) != matched
        or (matching and len(rows) != match["rows"])
        or len({r["row_ordinal"] for r in rows}) != len(rows)
    ):
        raise ValueError("market row count differs from verified index")
    counts = Counter(
        token(r["asset_id"]) for r in rows if r["event_type"] == "best_bid_ask"
    )
    canonical = canonical_asset(meta["tokens"], counts)
    result = replay_selected_market(meta, sorted(rows, key=receive_key), cid, counts)
    events = [e for e in result["events"] if e["primary"]]
    cells = [e["cells"]["5/50"] for e in events]
    filled = [c for c in cells if c["entry"] == "filled"]
    valued = [c for c in filled if c["net_mid"] is not None]
    return dict(
        hour=hour,
        slug=slug,
        rows=len(rows),
        fetched_bytes=reader.bytes_read,
        first_observed_book_ms=min(
            (
                receive_key(r)[0]
                for r in rows
                if r["event_type"] == "book" and token(r["asset_id"]) == canonical
            ),
            default=None,
        ),
        primary_events=len(events),
        event_bbo_checked=sum(e["bbo_match"] is not None for e in events),
        event_bbo_matches=sum(e["bbo_match"] is True for e in events),
        filled=len(filled),
        marked_mid=len(valued),
        net_mid_usd=sum(c["net_mid"] for c in valued),
        bbo_rows=result["bbo_rows"],
        bbo_matches=result["bbo_matches"],
        coverage="within-hour observed snapshots only; single-market diagnostic",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hour")
    p.add_argument("slug")
    p.add_argument("--max-mib", type=int, default=150)
    args = p.parse_args()
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    with LATEST.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update("running", args.slug, args.hour, pid=os.getpid())
        try:
            result = measure(args.slug, args.hour, args.max_mib * 1024**2)
        except BaseException as error:
            update(
                "failed",
                args.slug,
                args.hour,
                reason=f"{type(error).__name__}: {error}",
            )
            raise
        update("measured", args.slug, args.hour, result=result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
