"""Attach same-Mac Binance calibration and UTC sensitivity to a sealed B6 replay."""

from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
import gzip
import json
import sqlite3
from statistics import median

from latency.clock_quality import MAX_INTERVAL_MS, THRESHOLD_MS, bound
from latency.forward_paper.binance_clock import FOUR_HOURS, TRANSPORT
from latency.forward_paper.minute_io import minute_files, minute_id, read_minute


def calibration_points(rows):
    """Recompute the fastest of five midpoint offsets and check the recorded median."""
    points = []
    history = []
    seen = set()
    for r in sorted(rows, key=lambda r: r["ts_ms"]):
        ms = r["ts_ms"]
        samples = r.get("measurements", [])
        offset = r.get("offset")
        if r.get("transport") != TRANSPORT:
            continue
        history = [(t, val) for t, val in history if t >= ms - FOUR_HOURS]
        rejected = dict(available_ms=ms, source=r["source"], valid=False)
        if len(samples) != 5:
            # A failed refresh can still report a prior verified offset.
            if (
                not history
                or not points
                or not points[-1]["valid"]
                or offset != [history[-1][0], median(v for _, v in history)]
            ):
                points.append(rejected)
            continue
        if not isinstance(offset, (list, tuple)) or len(offset) != 2:
            points.append(rejected)
            continue
        if any(
            not isinstance(s, dict)
            or s.get("transport") != TRANSPORT
            or any(
                type(s.get(k)) is not int
                for k in ("from_ms", "until_ms", "server_ms", "mono_ns")
            )
            or not 0 <= s["until_ms"] - s["from_ms"] <= 1501
            for s in samples
        ):
            points.append(rejected)
            continue
        sampled_at = offset[0]
        if (
            type(sampled_at) is not int
            or not samples[-1]["until_ms"] <= sampled_at <= ms
            or any(
                a["until_ms"] > b["from_ms"] or a["mono_ns"] >= b["mono_ns"]
                for a, b in zip(samples, samples[1:])
            )
            or sampled_at in seen
        ):
            points.append(rejected)
            continue
        seen.add(sampled_at)
        best = min(samples, key=lambda s: s["until_ms"] - s["from_ms"])
        midpoint = (best["from_ms"] + best["until_ms"]) / 2 - best["server_ms"]
        history = [(t, val) for t, val in history if t >= sampled_at - FOUR_HOURS]
        history.append((sampled_at, midpoint))
        checked = median(val for _, val in history)
        if checked == offset[1]:
            points.append(
                dict(
                    valid=True,
                    available_ms=ms,
                    sampled_ms=sampled_at,
                    median_offset_ms=checked,
                    fastest_rtt_ms=best["until_ms"] - best["from_ms"],
                    source=r["source"],
                    measurements=samples,
                )
            )
        else:
            points.append(rejected)
    return points


def read_binance(paper, start, end):
    # The daily reducer indexes sealed minutes transactionally. Use its counts
    # only to skip files of unchanged size that contain zero clock events.
    indexed = {}
    db = paper / "reports.sqlite"
    if db.exists():
        try:
            with closing(
                sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
            ) as con:
                for name, size, counts in con.execute(
                    "SELECT name,bytes,counts FROM raw_files WHERE err IS NULL AND minute BETWEEN ? AND ?",
                    ((start - 2 * FOUR_HOURS) // 60000, end // 60000),
                ):
                    if json.loads(counts).get("clock", 0) == 0:
                        indexed[name] = size
        except (sqlite3.Error, TypeError, ValueError):
            indexed.clear()
    rows = []
    unreadable = []
    for path in minute_files(paper / "raw"):
        minute, _ = minute_id(path)
        if not (start - 2 * FOUR_HOURS) // 60000 <= minute <= end // 60000:
            continue
        if indexed.get(path.name) == path.stat().st_size:
            continue
        try:
            with read_minute(path) as stream:
                batch = [
                    json.loads(line)
                    for line in stream
                    if line.startswith(b'{"type":"clock",')
                ]
            rows.extend(
                dict(row, source=path.name) for row in batch if row["ts_ms"] <= end
            )
        except (EOFError, ValueError, OSError):
            unreadable.append(path.name)
    points = calibration_points(rows)
    # A damaged minute could contain a refresh. Resume coverage after the
    # next independently verified batch from a fully readable minute.
    bad_minutes = {int(name.split(".", 1)[0]) for name in unreadable}
    points = [p for p in points if p["available_ms"] // 60_000 not in bad_minutes]
    points.extend(
        dict(valid=False, available_ms=int(name.split(".", 1)[0]) * 60_000, source=name)
        for name in unreadable
    )
    return sorted(points, key=lambda p: p["available_ms"]), unreadable


def covered(points, start, end):
    if end < start:
        return False
    until = None
    for point in points:
        available = point["available_ms"]
        if available > end:
            break
        if available > start and (until is None or available > until):
            return False
        until = point["sampled_ms"] + FOUR_HOURS if point["valid"] else None
    return until is not None and end <= until


def clocks_from_capture(run):
    samples = []
    for path in sorted(run.glob("*.jsonl.gz")):
        with gzip.open(path, "rb") as stream:
            for line in stream:
                if line.startswith(b'{"kind":"clock",'):
                    row = json.loads(line)
                    try:
                        value = bound(row)
                    except (KeyError, TypeError, ValueError):
                        value = None
                    samples.append((row["recv_ns"] // 1_000_000, value))
    return sorted(samples)


def ntp_status(times, bounds, start, end):
    lo = bisect_right(times, start) - 1
    hi = bisect_right(times, end - 1)
    if lo < 0 or hi >= len(times):
        return "unknown"
    if any(times[i + 1] - times[i] > MAX_INTERVAL_MS for i in range(lo, hi)):
        return "unknown"
    values = bounds[lo : hi + 1]
    if any(v is not None and v > THRESHOLD_MS for v in values):
        return "over"
    return "within" if all(v is not None for v in values) else "unknown"


def measure(run, report, validation, paper):
    first = validation["first_ws_ns"] // 1_000_000
    last = validation["last_ws_ns"] // 1_000_000
    points, unreadable = read_binance(paper, first, last)
    checks = clocks_from_capture(run)
    times, bounds = [s[0] for s in checks], [s[1] for s in checks]
    windows = {}
    for slug in report["full_5m_windows_with_official_resolution"]:
        begin = int(slug.rsplit("-", 1)[1]) * 1000
        end = begin + 300_000
        windows[slug] = dict(
            binance=covered(points, begin, end),
            ntp=ntp_status(times, bounds, begin, end),
        )
    reasons = Counter()
    seconds = set()
    intent = False
    tallies = {
        name: dict(decisions=0, intents=0, fills=0, realized_net_usd="0")
        for name in ("all", "without_ntp_warnings")
    }
    clean_lots = defaultdict(list)
    clean_net_available = True
    tainted = False
    with (run / "paper/decisions.jsonl").open() as stream:
        for line in stream:
            r = json.loads(line)
            kind = r.get("kind")
            if kind == "fill_tainted":
                tainted = True
            if kind not in {"decision", "fill", "realized"}:
                continue
            end = r["recv_ns"] // 1_000_000
            start = r.get("signal_recv_ns", r["recv_ns"]) // 1_000_000
            clean = ntp_status(times, bounds, start, end) == "within"
            key = (r.get("slug"), r.get("token"))
            if kind == "decision":
                reasons[r["reason"]] += 1
                seconds.add(end // 1000)
                intent |= r["action"] == "intent" and covered(points, end, end)
            clean_result = None
            if kind == "fill" and clean:
                if r.get("side") == "BUY":
                    size = Decimal(r["size"])
                    clean_lots[key].append(
                        (size, size * Decimal(r["price"]) + Decimal(r["fee"]))
                    )
                else:
                    clean_net_available = False
            if kind == "realized":
                # The legacy lock-in rule holds each purchased lot to settlement.
                # Value only retained fills, even if the same token has mixed timing.
                lots = clean_lots.pop(key, [])
                clean = bool(lots)
                if clean:
                    payout_per_share = Decimal(r["payout"]) / Decimal(r["size"])
                    clean_result = sum(
                        (size * payout_per_share - cost for size, cost in lots),
                        Decimal(0),
                    )

            for name, stats in tallies.items():
                if name == "without_ntp_warnings" and not clean:
                    continue
                if kind == "decision":
                    stats["decisions"] += 1
                    stats["intents"] += int(r["action"] == "intent")
                elif kind == "fill":
                    stats["fills"] += 1
                else:
                    stats["realized_net_usd"] = str(
                        Decimal(stats["realized_net_usd"])
                        + (
                            clean_result
                            if name == "without_ntp_warnings"
                            else Decimal(r["net"])
                        )
                    )
    if not clean_net_available:
        tallies["without_ntp_warnings"]["realized_net_usd"] = None
    if tainted:
        for stats in tallies.values():
            stats["realized_net_usd"] = None
    gaps = validation.get("gap_reasons", {})
    return dict(
        version=3,
        calibration_batches=points,
        unreadable_clock_minutes=unreadable,
        windows=windows,
        observed_intent_with_binance=intent,
        ntp_samples=checks,
        outcome=tallies,
        first_ws_ms=first,
        last_ws_ms=last,
        recorded_feed_seconds=(last - first) / 1000,
        decision_seconds=len(seconds),
        decision_reasons=dict(reasons),
        market_gap_reasons=gaps,
        continuous_no_intent_48h=(
            last - first >= 48 * 3600_000
            and not tallies["all"]["intents"]
            and not any(
                reason not in {"rest_book_disagrees", "unsubscribed"} for reason in gaps
            )
            and covered(points, first, last)
        ),
    )
