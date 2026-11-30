"""Incrementally reduce archived rows to anonymization-free public market count masks."""

import fcntl
import gzip
import json
import os
import time

import pyarrow as pa
import pyarrow.compute as pc

from latency.book_gate.one_market import Remote
from latency.book_gate.part_b_net import Reader, protect
from latency.disk_policy import RECORDER_STOP
from latency.run import write_json
from latency.tape_sweep.finalize import disk_used
from .stale_scan import OUT, WEB, directory, hours, list_days, manifest, stamp, utc

QUOTE_TYPES = ["book", "price_change", "best_bid_ask"]


class SmallRanges(Remote):
    def get(self, lo, hi):
        # Give the shared transfer lock back between chunks of a busy row group.
        step = 1024**2
        return b"".join(
            self.reader.fetch(
                self.url, min(i + step, hi) - i, (i, min(i + step, hi) - 1, self.size)
            )
            for i in range(lo, hi, step)
        )


def counts(col, start_ms, targets):
    assets = pc.cast(col["market"], pa.binary())
    venue = pc.cast(col["timestamp"], pa.int64())
    arrival = pc.add(venue, col["recv_lag_ms"])
    ev = pc.cast(col["event_type"], pa.string())
    kind = pc.if_else(
        pc.is_in(ev, value_set=pa.array(QUOTE_TYPES)),
        1,
        pc.if_else(pc.equal(ev, "last_trade_price"), 2, 0),
    )
    keep = pc.and_(
        pc.greater_equal(arrival, start_ms), pc.less(arrival, start_ms + 3_600_000)
    )
    valid = pc.sum(pc.cast(keep, pa.int64())).as_py() or 0
    offset = pc.divide(pc.subtract(arrival, start_ms), 60_000)
    batch = pa.table({"market": assets, "minute": offset, "kind": kind}).filter(keep)
    # Each returned row describes one market, minute and event class; never retain raw prices.
    groups = batch.group_by(["market", "minute", "kind"], use_threads=False).aggregate(
        [([], "count_all")]
    )
    markets = {}
    btc = {}
    for cid, minute, k, n in zip(
        *(groups[x].to_pylist() for x in ("market", "minute", "kind", "count_all")),
        strict=True,
    ):
        name = cid.hex()
        flags = markets.setdefault(name, [0, 0, 0, 0])
        bit = 1 << minute
        flags[0] += n
        flags[1] |= bit
        if k:
            flags[1 + k] |= bit
        if name in targets:
            relative = minute - targets[name]
            if 0 <= relative < 5:
                entry = btc.setdefault(name, [[0, 0, 0] for _ in range(5)])[relative]
                entry[k] += n
    return dict(input=len(assets), inside=valid, markets=markets, btc=btc)


def combine(target, extra):
    target["input"] += extra["input"]
    target["inside"] += extra["inside"]
    for cid, (n, m, q, t) in extra["markets"].items():
        cur = target["markets"].setdefault(cid, [0, 0, 0, 0])
        cur[0] += n
        cur[1] |= m
        cur[2] |= q
        cur[3] |= t
    for cid, values in extra["btc"].items():
        base = target["btc"].setdefault(cid, [[0] * 3 for _ in range(5)])
        for a, b in zip(base, values, strict=True):
            for i in range(3):
                a[i] += b[i]


def load_gz(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def store(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", compresslevel=2) as stream:
        json.dump(data, stream, separators=(",", ":"))
    tmp.replace(path)


def location(hour, f):
    return OUT / "parts" / hour / (f["file"] + ".coverage.gz")


def scan_file(man, f, reader, state):
    h = man["hour"]
    dest = location(h, f)
    if dest.exists():
        return
    portion = OUT / "groups" / h / f["file"]
    start = stamp(h + ":00:00+00:00")
    targets = {
        m["market"]["cid"][2:]: (m["start_ms"] - start) // 60000
        for m in man["targets"]
        if m["market"]
    }
    source = SmallRanges(reader, f"{WEB}/{directory(h)}/{f['file']}", f["size"])
    if (
        source.meta.num_row_groups != f["row_groups"]
        or source.meta.num_rows != f["rows"]
    ):
        raise ValueError("Parquet footer disagrees with archive manifest")
    total = dict(input=0, inside=0, markets={}, btc={})
    current = {}

    def progress(**kw):
        key = (kw.get("bytes_received"), kw.get("bytes"))
        if time.monotonic() - current.get("at", 0) > 20:
            state(
                "scanning",
                hour=h,
                file=f["file"],
                row_group=current.get("g"),
                groups=f["row_groups"],
                response_progress=key,
            )
            current["at"] = time.monotonic()

    reader.progress = progress
    for g in range(source.meta.num_row_groups):
        protect()
        current["g"] = g
        groupfile = portion / f"{g}.json.gz"
        if groupfile.exists():
            chunk = load_gz(groupfile)
        else:
            state(
                "scanning", hour=h, file=f["file"], row_group=g, groups=f["row_groups"]
            )
            # Read exactly the selected physical columns, excluding depth, keys and wallet fields.
            col = {
                k: source.group(g, [k])[k]
                for k in ("market", "timestamp", "recv_lag_ms", "event_type")
            }
            chunk = counts(col, start, targets)
            store(groupfile, chunk)
        combine(total, chunk)
    if (
        total["input"] != f["rows"]
        or sum(r[0] for r in total["markets"].values()) != total["inside"]
    ):
        raise ValueError("Parquet row totals differ from the coverage masks")
    total.update(
        hour=h,
        file=f["file"],
        category=f["category"],
        sha256=f["sha256"],
        manifest_sha256=man["manifest_sha256"],
    )
    store(dest, total)
    for g in range(source.meta.num_row_groups):
        (portion / f"{g}.json.gz").unlink(missing_ok=True)


def run():
    reader = Reader("c11")
    OUT.mkdir(parents=True, exist_ok=True)

    def state(phase, **payload):
        write_json(
            OUT / "scan-status.json",
            dict(
                state=phase,
                updated=utc(),
                pid=(os.getpid() if phase == "scanning" else None),
                requests=reader.requests,
                fetched_bytes=reader.bytes,
                **payload,
            ),
        )

    os.nice(15)
    with (OUT / "scan.lock").open("a") as job:
        fcntl.flock(job, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            list_days(reader)
            stamps = hours()
            # Publish pilot windows from all dates before deeper crypto and broad-market coverage.
            for tier, cohort in (
                ("crypto", stamps[:3]),
                ("other", stamps[:1]),
                ("crypto", stamps[3:]),
                ("other", stamps[1:]),
            ):
                for h in cohort:
                    man = manifest(h, reader)
                    for f in man["files"]:
                        if (f["category"] == "crypto") != (
                            tier == "crypto"
                        ) or location(h, f).exists():
                            continue
                        if disk_used() >= RECORDER_STOP:
                            state("disk_pause", hour=h)
                            return
                        state(
                            "scanning",
                            hour=h,
                            file=f["file"],
                            row_group=0,
                            groups=f["row_groups"],
                        )
                        scan_file(man, f, reader, state)
                        from .stale_report import checkpoint

                        checkpoint()
            state("complete")
        except PermissionError:
            state("stopped", reason="archive host refused; see shared transfer policy")
        except BaseException as exc:
            state("stopped", reason=type(exc).__name__ + ": " + str(exc)[:200])
            raise


if __name__ == "__main__":
    run()
