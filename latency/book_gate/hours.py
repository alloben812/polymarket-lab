"""Independent NHL archive gate, using receipt-ordered observations across hour boundaries."""

import argparse
from datetime import UTC, datetime, timedelta
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from latency.nhl.replay import replay_game
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until
from .frames import frames, token
from .one_market import FIELDS
from .preflight import HOURS, ROOT, Reader

OUT = DATA / "book_gate" / "hours"
SOURCE = Path(__file__).parent
HOUR = 3_600_000
EXPECTED = dict(zip(HOURS, [38.7, 20.7, 154.3, 91.4, 48.2]))
VERSION = 1


def nearby(hour, delta):
    return (datetime.fromisoformat(hour) + timedelta(hours=delta)).strftime(
        "%Y-%m-%dT%H"
    )


def ms(hour):
    return int(datetime.fromisoformat(hour).replace(tzinfo=UTC).timestamp() * 1000)


def protect():
    # Yield before each network request and row group so macro recorders take priority.
    while end := exclusion_until(time.time(), safety=60):
        time.sleep(min(30, max(1, end - time.time())))


class Archive:
    def __init__(self, status=lambda **fields: None):
        self.reader = Reader()
        self.bytes = 0
        self.maps = {}
        self.status = status

    def fetch(self, url, cap, digest=None, size=None):
        protect()
        data = self.reader.fetch(url, cap)
        self.bytes += len(data)
        if size is not None and size != len(data):
            raise ValueError("unexpected archive object size")
        if digest and sha256(data).hexdigest() != digest:
            raise ValueError("archive object SHA-256 mismatch")
        return data

    def manifest(self, hour):
        base = f"{ROOT}/{hour[:10]}/{hour[11:]}"
        data = self.fetch(f"{base}/{hour}.manifest.json", 4_000_000)
        doc = json.loads(data)
        if doc["hour"] != hour.replace("T", "/") or doc["layout_check"] != "PASS":
            raise ValueError("unexpected hour or incomplete archive layout")
        pinned = {
            r["hour"]: r
            for r in json.loads((SOURCE / "gate_metadata.json").read_bytes())["hours"]
        }
        if (
            hour in pinned
            and sha256(data).hexdigest() != pinned[hour]["manifest_sha256"]
        ):
            raise ValueError("gate manifest changed")
        return base, doc

    def canonical(self, doc):
        spec = doc["canonical_token_map"]
        key = spec["sha256"]
        if key not in self.maps:
            path = spec["object"]
            if not path.startswith("v3.1/maps/canonical-tokens-") or ".." in path:
                raise ValueError("unexpected canonical map location")
            blob = self.fetch(f"{ROOT.removesuffix('/v3.1')}/{path}", 128_000_000, key)
            self.maps[key] = pq.read_table(
                pa.BufferReader(blob),
                columns=["market", "canonical_token", "complement_token"],
            )
        return self.maps[key]

    def file(self, base, desc):
        name = desc["file"]
        if Path(name).name != name or desc["size"] > 600_000_000:
            raise ValueError("unsafe archive file or memory limit exceeded")
        blob = self.fetch(f"{base}/{name}", desc["size"], desc["sha256"], desc["size"])
        return pq.ParquetFile(pa.BufferReader(blob))

    def hour(self, hour, ids):
        base, doc = self.manifest(hour)
        cids = pa.array(ids, type=pa.binary(32))
        shards = {f["file"]: f for f in doc["files"] if f["category"] == "sports"}
        selected = []
        for desc in shards.values():
            if desc["role"] != "lean":
                continue
            name = desc["file"]
            self.status(archive_hour=hour, file=name, network_bytes=self.bytes)
            with self.file(base, desc) as lean:
                # A condition column pass avoids decompressing all price/depth rows.
                indices = []
                for i in range(lean.num_row_groups):
                    protect()
                    markets = lean.read_row_group(
                        i, columns=["market"], use_threads=False
                    )["market"]
                    ix = pc.indices_nonzero(pc.is_in(markets, value_set=cids))
                    if len(ix):
                        indices.append((i, ix))
                if not indices:
                    continue
                companion = shards[name[:-8] + ".provenance.parquet"]
                with self.file(base, companion) as provenance:
                    selected.extend(select_pair(lean, provenance, indices))
        if not selected:
            return None, doc
        return pa.concat_tables(selected), doc


def select_pair(lean, prov, groups):
    """Check both row groups and each selected ordinal before assigning its receive sequence."""
    if lean.num_row_groups != prov.num_row_groups:
        raise ValueError("archive provenance group count mismatch")
    tables = []
    for i, ix in groups:
        protect()
        cols = lean.read_row_group(i, columns=list(FIELDS), use_threads=False)
        provenance = prov.read_row_group(
            i, columns=["row_ordinal", "sequence"], use_threads=False
        )
        if len(cols) != len(provenance):
            raise ValueError("archive provenance length mismatch")
        chosen = cols.take(ix)
        seq = provenance.take(ix)
        if not chosen["row_ordinal"].equals(seq["row_ordinal"]):
            raise ValueError("archive provenance ordinal mismatch")
        selected = chosen.append_column("sequence", seq["sequence"])
        timestamp = pc.cast(
            pc.cast(selected["timestamp"], pa.timestamp("ms", tz="UTC")), pa.int64()
        )
        received = pc.add(timestamp, pc.cast(selected["recv_lag_ms"], pa.int64()))
        if received.null_count or seq["sequence"].null_count:
            raise ValueError("missing receive clock or sequence")
        tables.append(selected.append_column("received_ms", received))
    return tables


def causal_window(table, start, canonical):
    """Start at a witnessed book before the signal history, end after all target valuations."""
    t = table["received_ms"]
    tbl = table.filter(pc.less(t, start + HOUR + 611_000))
    snapshot = pc.and_(
        pc.equal(tbl["asset_id"], int(canonical).to_bytes(32)),
        pc.equal(tbl["event_type"], "book"),
    )
    books = tbl["received_ms"].filter(snapshot)
    early = books.filter(pc.less_equal(books, start - 100_000))
    first = pc.min(books).as_py()
    if len(early):
        seed = pc.max(early).as_py()
        tbl = tbl.filter(pc.greater_equal(tbl["received_ms"], seed))
    else:
        seed = None
    return (
        tbl.sort_by(
            [
                ("received_ms", "ascending"),
                ("sequence", "ascending"),
                ("row_ordinal", "ascending"),
            ]
        ),
        seed,
        first,
    )


def row_iterator(table):
    for batch in table.to_batches(max_chunksize=1500):
        yield from batch.to_pylist()


def mark_game(meta, cid, canon, table, start):
    canon_id = token(canon["canonical_token"])
    other = token(canon["complement_token"])
    if {canon_id, other} != set(meta["tokens"]):
        raise ValueError("archive canonical map does not agree with Gamma tokens")
    win, seed, first = causal_window(table, start, canon_id)
    hrows = win.filter(
        pc.and_(
            pc.greater_equal(win["received_ms"], start),
            pc.less(win["received_ms"], start + HOUR),
        )
    )
    updates = (
        pc.sum(
            pc.cast(
                pc.and_(
                    pc.equal(hrows["asset_id"], canon["canonical_token"]),
                    pc.is_in(
                        hrows["event_type"],
                        value_set=pa.array(["book", "price_change"]),
                    ),
                ),
                pa.int64(),
            )
        ).as_py()
        or 0
    )
    measured = replay_game(
        dict(meta, tokens=[canon_id, other]), frames(row_iterator(win), cid, canon_id)
    )
    events = [
        e
        for e in measured["events"]
        if start <= e["t0_ns"] // 1_000_000 < start + HOUR and e["primary"]
    ]
    filled = [
        e["cells"]["5/50"] for e in events if e["cells"]["5/50"]["entry"] == "filled"
    ]
    valued = [c["net_mid"] for c in filled if c["net_mid"] is not None]
    return dict(
        market_id=meta["market_id"],
        slug=meta["slug"],
        canonical_token=canon_id,
        rows=len(hrows),
        canonical_updates=updates,
        seed_ms=seed,
        first_book_ms=first,
        initial_book=bool(first is not None and first <= start),
        events=len(events),
        filled=len(filled),
        valued=len(valued),
        net_mid_usd=sum(valued),
        event_bbo_checked=sum(e["bbo_match"] is not None for e in events),
        event_bbo_matched=sum(e["bbo_match"] is True for e in events),
        bbo_rows=measured["bbo_rows"],
        bbo_matches=measured["bbo_matches"],
    )


def run_hour(hour, universe, arc, warmup_hours=1):
    if not 1 <= warmup_hours <= 24:
        raise ValueError("warmup_hours must be between 1 and 24")
    start = ms(hour)
    ids = {
        bytes.fromhex(s.removeprefix("0x")): universe["markets"][s]
        for s in universe["hours"][hour]
    }
    if not ids:
        raise ValueError("empty candidate universe")
    before, count = arc.bytes, len(ids)
    inputs = []
    for offset in range(-warmup_hours, 2):
        h = nearby(hour, offset)
        table, doc = arc.hour(h, list(ids))
        if offset == 0:
            canonical = arc.canonical(doc)
            selected = canonical.filter(
                pc.is_in(
                    canonical["market"],
                    value_set=pa.array(list(ids), type=pa.binary(32)),
                )
            )
            mapping = {r["market"]: r for r in selected.to_pylist()}
            if len(mapping) != len(selected):
                raise ValueError("duplicate canonical entry")
        if table is not None:
            if offset == 1:
                table = table.filter(
                    pc.less(table["received_ms"], start + HOUR + 611_000)
                )
            inputs.append(table)
    if not inputs:
        raise ValueError("no archive rows for any candidate")
    all_rows = pa.concat_tables(inputs)
    present = set(pc.unique(all_rows["market"]).to_pylist())
    results = []
    problems = {}
    for cid, meta in ids.items():
        if cid not in present:
            continue
        rows = all_rows.filter(pc.equal(all_rows["market"], cid))
        if cid not in mapping:
            problems[meta["slug"]] = "missing canonical map entry"
            continue
        try:
            results.append(mark_game(meta, cid, mapping[cid], rows, start))
        except (ValueError, KeyError) as exc:
            problems[meta["slug"]] = str(exc)
    totals = {
        k: sum(r[k] for r in results)
        for k in (
            "rows",
            "events",
            "filled",
            "valued",
            "net_mid_usd",
            "event_bbo_checked",
            "event_bbo_matched",
        )
    }
    absent_initial = [
        r["slug"] for r in results if r["canonical_updates"] and not r["initial_book"]
    ]
    return dict(
        version=VERSION,
        hour=hour,
        universe_count=count,
        warmup_hours=warmup_hours,
        observed_markets=len(present),
        markets=results,
        input_bytes=arc.bytes - before,
        missing_initial=absent_initial,
        read_errors=problems,
        totals=totals,
        expected_mid_usd=EXPECTED[hour],
        delta_mid_usd=totals["net_mid_usd"] - EXPECTED[hour],
        all_fills_valued=totals["valued"] == totals["filled"],
    )


def gate_summary(reports, universe):
    """Compare all registered hours and keep data quality independent of P&L."""
    hours_seen = [h for h in HOURS if h in reports]
    totals = {
        field: sum(reports[h]["totals"][field] for h in hours_seen)
        for field in ("events", "filled", "valued", "net_mid_usd", "event_bbo_matched")
    }
    archive_hours = universe.get("archive_hours", {})
    problems = {}
    rows = []
    for hour in hours_seen:
        rep = reports[hour]
        items = []
        if rep.get("version") != VERSION or rep["hour"] != hour:
            raise ValueError("incompatible or mismatched hour report")
        if rep["read_errors"]:
            items.append("market_read_errors")
        if rep["missing_initial"]:
            items.append("missing_opening_depth")
        if not rep["all_fills_valued"]:
            items.append("missing_10_minute_valuation")
        if hour not in archive_hours:
            items.append("independent_archive_universe_pending")
        else:
            required = {
                str(universe["markets"][cid]["market_id"])
                for cid in archive_hours[hour]
            }
            observed = {str(m["market_id"]) for m in rep["markets"] if m["rows"]}
            # Archive partitions by exchange timestamps; report rows by receipt.
            # Any one-sided difference remains auditable before a reproduction pass.
            if required != observed:
                items.append("archive_universe_differs")
        if items:
            problems[hour] = items
        rows.append(
            dict(
                hour=hour,
                independent=rep["totals"],
                expected_mid_usd=EXPECTED[hour],
                difference_usd=rep["delta_mid_usd"],
            )
        )
    controls = dict(events=99, filled=65, net_mid_usd=353)
    bbo_fraction = (
        totals["event_bbo_matched"] / totals["events"] if totals["events"] else None
    )
    matches = (
        totals["events"] == 99
        and totals["filled"] == 65
        and abs(totals["net_mid_usd"] - 353) <= 353 * 0.03
    )
    full = len(hours_seen) == len(HOURS)
    if not full:
        verdict = "in_progress"
    elif problems:
        verdict = "incomplete"
    elif matches and bbo_fraction is not None and bbo_fraction >= 0.97:
        verdict = "reproduced"
    else:
        verdict = "mismatch"
    return dict(
        hours_computed=len(hours_seen),
        hours_required=len(HOURS),
        per_hour=rows,
        totals=totals,
        controls=controls,
        bbo_fraction=bbo_fraction,
        gaps=problems,
        comparison=verdict,
    )


def summary(universe):
    reports = {
        h: json.loads(p.read_bytes())
        for h in HOURS
        if (p := OUT / (h + ".json")).exists()
    }
    return gate_summary(reports, universe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=SOURCE / "universe.json")
    parser.add_argument("--hour", choices=HOURS, action="append")
    parser.add_argument(
        "--summary",
        action="store_true",
        help="report aggregate, missing evidence and frozen controls without fetching",
    )
    parser.add_argument(
        "--warmup-hours", type=int, default=1, choices=range(1, 25), metavar="N"
    )
    args = parser.parse_args()
    universe = json.loads(args.universe.read_bytes())
    if args.summary:
        print(json.dumps(summary(universe), indent=2))
        return
    hours = args.hour or HOURS
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def progress(**fields):
            write_json(
                OUT / "status.json",
                dict(version=VERSION, checked_ms=time.time_ns() // 1_000_000, **fields),
            )

        for hour in hours:

            def update(**fields):
                progress(state="running", target_hour=hour, pid=os.getpid(), **fields)

            arc = Archive(update)
            update()
            try:
                result = run_hour(hour, universe, arc, args.warmup_hours)
            except Exception as exc:
                progress(
                    state="failed",
                    target_hour=hour,
                    reason=f"{type(exc).__name__}: {exc}",
                    network_bytes=arc.bytes,
                )
                raise
            write_json(OUT / (hour + ".json"), result)
            print(hour, json.dumps(result["totals"]), flush=True)
        write_json(OUT / "comparison.json", summary(universe))
        progress(state="finished", hours=hours)


if __name__ == "__main__":
    main()
