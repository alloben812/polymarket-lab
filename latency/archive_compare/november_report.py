"""Verify and combine the four sealed November hours offline. Output is deterministic."""

from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from latency.clock_quality import ClockSeries, bound

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"


def load(path):
    raw = path.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def interval_ms(samples):
    """Union of half-open wall-clock intervals, including overlapping markets."""
    total = 0
    last_end = 0
    for a, b in sorted((s["venue_start_ms"], s["venue_end_ms"]) for s in samples):
        total += max(0, b - max(a, last_end))
        last_end = max(last_end, b)
    return total


def bracket(rows, times, start, end):
    lo = bisect_right(times, start) - 1
    hi = bisect_right(times, end - 1)
    return rows[lo : hi + 1] if 0 <= lo and hi < len(rows) else []


def clocks(samples, btc_run):
    (path,) = (DATA / "c4-legacy" / "runs").glob(f"*/{btc_run}/b6-clock-131.json")
    btc, digest = load(path)
    sources = {path.name: digest}
    results = []
    for s in samples:
        a, b = s["venue_start_ms"], s["venue_end_ms"]
        if s["source"] == "btc":
            rows = btc["ntp_samples"]
            observations = bracket(rows, [r[0] for r in rows], a, b)
            flag = btc["windows"][s["slug"]]["ntp"]
        else:
            series = ClockSeries.read(a, b, DATA / "mac-clock")
            span = bracket(series.rows, series.ends, a, b)
            observations = [[r["end_ms"], bound(r)] for r in span]
            flag = series.classify(a, b)
            for r in span:
                # Recorder assigns the slot just before both UTC queries start.
                key = f"{r['start_ms'] // 600000}.json"
                recorded, sha = load(DATA / "mac-clock" / key)
                if recorded != r:
                    raise ValueError(f"NTP source does not match {key}")
                sources[key] = sha
        results.append(
            dict(
                slug=s["slug"],
                start_ms=a,
                ntp_quality_20ms=flag,
                bracketing_observations_end_ms_and_bound_ms=observations,
            )
        )
    return dict(sources_sha256=sources, samples=results)


def report():
    cohort, spec = load(HERE / "cohort.json")
    baseline, baseline_sha = load(HERE / "mac-sample-20261130.json")
    root = DATA / "archive_compare"
    pinned, _ = load(root / "pinned-revision.json")
    if pinned["cohort_sha256"] != spec:
        raise ValueError("changed cohort")
    desired = cohort["samples"]
    hours, samples, hashes = {}, [], {}
    totals, bbo = Counter(), Counter()
    for h in sorted({s["venue_start_ms"] // 3600000 % 24 for s in desired}):
        path = root / f"2026-11-30T{h:02d}.json"
        document, digest = load(path)
        if (document["hour"], document["revision"], document["cohort_sha256"]) != (
            f"{h:02d}",
            pinned["revision"],
            spec,
        ):
            raise ValueError(f"incorrect seal for {path.name}")
        if (
            document["market_index_verified"] is not True
            or len(bytes.fromhex(document["manifest_sha256"])) != 32
        ):
            raise ValueError(f"unverified market index or manifest for {path.name}")
        hours[document["hour"]] = document
        hashes[path.name] = digest
        samples.extend(document["samples"])
    if [
        {k: s[k] for k in want} for s, want in zip(samples, desired, strict=True)
    ] != desired:
        raise ValueError("market, token order or window differs from the frozen cohort")

    keys = (
        "mac_events",
        "archive_events",
        "matched_occurrences",
        "unmatched_mac",
        "unmatched_archive",
        "duplicate_matched_occurrences_without_latency",
    )
    for s, original in zip(samples, baseline["local_sample"], strict=True):
        n = s["archive_minus_mac_ms"]["n"]
        if (
            s["slug"],
            s["venue_start_ms"],
            s["venue_end_ms"],
            s["mac_events"],
            s["mac_protocol_messages_by_kind"],
        ) != (
            original["slug"],
            original["start"],
            original["end"],
            original["events"],
            original["mac_protocol_messages_by_kind"],
        ):
            raise ValueError("local baseline changed")
        q, matches = s["best_quotes"], s["matched_occurrences"]
        if (
            s["unmatched_mac"] + matches != s["mac_events"]
            or s["unmatched_archive"] + matches != s["archive_events"]
            or s["duplicate_matched_occurrences_without_latency"] + n != matches
            or q["equal"] > q["comparable"]
            or q["ambiguous"] + q["comparable"] != q["same_token_and_venue_ms"]
        ):
            raise ValueError("invalid event or quote denominator")
        totals.update({k: s[k] for k in keys})
        totals["unique_latency_pairs"] += n
        bbo.update({k: v for k, v in q.items() if k != "match_fraction"})
    return dict(
        revision=pinned["revision"],
        cohort_sha256=spec,
        baseline_sha256=baseline_sha,
        hourly_file_sha256=hashes,
        hours=hours,
        sample_count=len(samples),
        distinct_wall_ms=interval_ms(samples),
        sum_market_ms=sum(s["venue_end_ms"] - s["venue_start_ms"] for s in samples),
        totals=dict(totals),
        best_quotes=dict(bbo),
        mac_clock=clocks(desired, cohort["btc_run"]),
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
