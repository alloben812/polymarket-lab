"""Reconcile every third-session candle rejection from two bounded local tape intervals."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import gzip
import json
import runpy

ROOT = Path(__file__).resolve().parents[1] / "data/c4-legacy"
RUNTIME = "c9fc535483462d9707a462d4dba4936e658bf9d5d80aec1247e8d0861b3b9e27"
RUN = "20261130T194911Z-383d25"
B6 = "79c7906ddd31a507da627d2d40515434e08ec1168e2128b812901ad883924a5c"
VALIDATION = "fa6a697a9d084a91980da604ffd741696036fe633338e342dceca3b788c763af"
FROZEN = {
    "validate.py": "7dcd996929f47a02a2d001c16d0a3591db770b8893fe11689f993771eefff9dd",
    "lockin.py": "be33425e00dfa83aab280b96285dc8a5152fe903a2c2cca8b164a84207ead8a0",
    "candle_metrics.py": "2fa63159e6fd1969d6c5b694cce726f352ee71f2a70462480f3e9df30f2f12bb",
    "reference.py": "3b3ac770fb4791f5e7cb5f3bbe6516c0dc3fb40e0a97bf7173798e65318415b3",
}
BILLION = 10**9


def checked(path, digest):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Different input: {path.name}")
    return raw


def utc(ns):
    return (
        datetime.fromtimestamp(ns // BILLION, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        + f".{ns % BILLION:09d}Z"
    )


def interval(run, first_minute, last_minute, tolerance):
    clocks = []
    bars = 0
    rejected = {}
    sources = Counter()
    journal_leads = []
    source_leads = []
    prices = []
    inputs = {}
    for minute in range(first_minute, last_minute + 1):
        file = run / f"{minute:012d}.jsonl.gz"
        raw = file.read_bytes()
        inputs[file.name] = sha256(raw).hexdigest()
        with gzip.GzipFile(fileobj=BytesIO(raw)) as f:
            for line in f:
                if not line.startswith((b'{"kind":"clock",', b'{"kind":"reference",')):
                    continue
                row = json.loads(line)
                if row["kind"] == "clock":
                    bound = tolerance(row)
                    absolute = max(
                        abs(s["offset_ms"]) + s["uncertainty_ms"]
                        for s in row["servers"].values()
                    )
                    clocks.append(
                        dict(
                            utc=utc(row["recv_ns"]),
                            ns=row["recv_ns"],
                            offset_plus_uncertainty_ms=round(absolute, 6),
                            tolerance_ns=bound,
                        )
                    )
                    continue
                if len(clocks) != 1:
                    continue
                now = row["recv_ns"]
                if not 0 <= now - clocks[0]["ns"] <= 620 * BILLION:
                    raise ValueError("Clock age exceeded the validator limit")
                for (sec, price), recorded_lag in zip(
                    row["bars"], row["close_lag_ns"], strict=True
                ):
                    bars += 1
                    journal_lead = (sec + 1) * BILLION - now
                    source_lead = (sec + 1) * BILLION - row["source_recv_ns"]
                    if recorded_lag != -source_lead:
                        raise ValueError("Saved per-candle lag differs")
                    if float(price) > 0 and journal_lead <= clocks[0]["tolerance_ns"]:
                        continue
                    if sec in rejected or row["symbol"] != "BTCUSDT":
                        raise ValueError("Duplicate or unrelated rejected candle")
                    rejected[sec] = row["ordinal"]
                    sources[row["source"]] += 1
                    prices.append(float(price))
                    journal_leads.append(journal_lead)
                    source_leads.append(source_lead)
    if (
        len(clocks) != 2
        or clocks[0]["tolerance_ns"] != 0
        or clocks[1]["tolerance_ns"] <= 0
    ):
        raise ValueError("Expected the observed pair of clock measurements")
    return dict(
        clocks=clocks,
        examined_bars=bars,
        rejected=len(rejected),
        rejected_sources=dict(sources),
        first_rejected_open_s=min(rejected),
        last_rejected_open_s=max(rejected),
        journal_early_ns=[min(journal_leads), max(journal_leads)],
        source_early_ns=[min(source_leads), max(source_leads)],
        nonpositive_prices=sum(v <= 0 for v in prices),
        price_usd_range=[min(prices), max(prices)],
        input_sha256=inputs,
    ), rejected


def audit():
    run = ROOT / "runs" / RUNTIME / RUN
    live = ROOT / RUNTIME / "live"
    for file, digest in FROZEN.items():
        checked(live / file, digest)
    tolerance = runpy.run_path(str(live / "candle_metrics.py"))["clock_tolerance"]
    evidence = json.loads(checked(run / "b6-evidence.json", B6))
    validation = json.loads(checked(run / "validation.json", VALIDATION))
    if evidence["capture_errors"] != validation["errors"]:
        raise ValueError("Aggregate validation differs")
    windows = []
    invalid = {}
    for a, b in [(29934529, 29934539), (29935030, 29935040)]:
        window, observed = interval(run, a, b, tolerance)
        if invalid.keys() & observed.keys():
            raise ValueError("Overlapping intervals")
        invalid.update(observed)
        windows.append(window)
    if len(invalid) != validation["errors"]["invalid_or_future_candle"]:
        raise ValueError("Bounded intervals do not exhaust the full report")
    evidence_hash = evidence["sha256"]["decisions.jsonl"]
    raw = checked(run / "paper/decisions.jsonl", evidence_hash["live_sha256"])
    kinds = Counter()
    reasons = Counter()
    missing = Counter()
    ref_late = Counter()
    intents = defaultdict(list)
    closed = Counter()
    for line in raw.splitlines():
        item = json.loads(line)
        kind = item["kind"]
        kinds[kind] += 1
        if kind == "closed":
            closed[item["reason"]] += 1
        if kind != "decision":
            continue
        reason = item["reason"]
        reasons[reason] += 1
        snap = item["snapshot"]
        if reason == "reference_gap":
            sec = snap["reference_missing_open_s"]
            if sec not in invalid or invalid[sec] >= item["ordinal"]:
                raise ValueError("Missing input not previously rejected")
            missing[sec] += 1
        if reason == "reference_late":
            sec = snap["model_open_s"]
            if sec in invalid:
                ref_late[
                    "rejected_row_already_seen"
                    if invalid[sec] < item["ordinal"]
                    else "rejected_row_not_yet_seen"
                ] += 1
            else:
                ref_late["other_model_second"] += 1
        if item["action"] == "intent":
            t = snap["model_open_s"]
            lo = min(item["market"]["start_ts"] - 60 + 1, t - 900)
            overlaps = sum(lo <= s <= t for s in invalid)
            if not (t + 1) * BILLION <= snap["reference_recv_ns"] <= item["recv_ns"]:
                raise ValueError("Intent's last candle not available at decision")
            intents[item["slug"]].append((lo, t, overlaps))
    return dict(
        runtime=RUNTIME,
        run=RUN,
        b6_sha256=B6,
        validation_sha256=VALIDATION,
        frozen_source_sha256=FROZEN,
        validated_and_sealed=evidence["validated_and_sealed"],
        replay=evidence["sha256"],
        capture_errors=validation["errors"],
        all_capture_rows=validation["records"],
        all_candles=validation["binance_seconds"],
        all_source_lag_ns=validation["binance_close_lag_ns_by_source"],
        intervals=windows,
        decision_kinds=dict(kinds),
        close_reasons=dict(closed),
        intent_count=evidence["observed_intents"],
        reference_gap_skips=reasons["reference_gap"],
        reference_gap_missing_seconds={str(k): v for k, v in sorted(missing.items())},
        reference_late_skips=reasons["reference_late"],
        reference_late_by_rejected_model_second=ref_late,
        intent_windows={
            s: dict(
                intents=len(a),
                first_required_open_s=min(x[0] for x in a),
                last_required_open_s=max(x[1] for x in a),
                intents_overlapping_rejected_seconds=sum(x[2] > 0 for x in a),
            )
            for s, a in intents.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
