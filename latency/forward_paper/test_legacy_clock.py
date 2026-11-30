import gzip
import json

from latency.forward_paper import legacy, legacy_clock as clock
from latency.forward_paper.binance_clock import FOUR_HOURS, TRANSPORT


def batch(start, value):
    measurements = []
    for i, rtt in enumerate([20, 10, 12, 22, 24]):
        lo = start + i * 30
        measurements.append(
            dict(
                from_ms=lo,
                until_ms=lo + rtt,
                server_ms=lo + rtt // 2 - (value if i == 1 else 999),
                mono_ns=lo * 1_000_000,
                transport=TRANSPORT,
            )
        )
    return dict(
        ts_ms=start + 155,
        offset=[start + 150, value],
        source="sample",
        transport=TRANSPORT,
        measurements=measurements,
    )


def test_exchange_calibration_is_causal_five_request_median_and_expires():
    first = batch(1000, 3)
    later = batch(2000, 7)
    later["offset"][1] = 5
    points = clock.calibration_points([later, first])
    assert [p["median_offset_ms"] for p in points] == [3, 5]
    assert not clock.covered(points, 1100, 1200)
    assert clock.covered(points, 1155, 2150 + FOUR_HOURS)
    assert not clock.covered(points, 1155, 2151 + FOUR_HOURS)
    # A faulty median blocks coverage until an independently reproduced one.
    faulty = batch(3000, 9)
    repaired = batch(4000, 1)
    repaired["offset"][1] = 5
    points = clock.calibration_points([first, later, faulty, repaired])
    assert not clock.covered(points, 2100, 4200)
    assert clock.covered(points, 4155, 5000)


def test_partial_batches_never_create_or_renew_calibration():
    row = batch(1000, 3)
    failed = dict(row, ts_ms=2000, measurements=row["measurements"][:4])
    assert not clock.covered(clock.calibration_points([failed]), 2000, 2100)
    points = clock.calibration_points([row, failed])
    assert clock.covered(points, 1155, 1150 + FOUR_HOURS)
    assert not clock.covered(points, 1155, 1151 + FOUR_HOURS)
    old = dict(row)
    del old["transport"]
    assert not clock.calibration_points([old])


def test_mixed_ntp_windows_fill_level_cash_flows_and_missing_probes(tmp_path):
    run = tmp_path / "run"
    ledger = run / "paper"
    raw = tmp_path / "forward-paper" / "raw"
    ledger.mkdir(parents=True)
    raw.mkdir(parents=True)
    recorded = batch(1000, 3)
    recorded.update(type="clock")
    # Match the wire format written by the paper service.
    data = dict(type=recorded.pop("type"), **recorded)
    with gzip.open(raw / "0.jsonl.gz", "wt") as f:
        f.write(json.dumps(data, separators=(",", ":")) + "\n")
    times = [(0, 1), (300_000, 1), (600_000, 1), (900_000, 22)]
    with gzip.open(run / "minute.jsonl.gz", "wt") as f:
        for t, bound in times:
            sample = dict(
                kind="clock",
                recv_ns=t * 1_000_000,
                servers={
                    h: dict(offset_ms=0, uncertainty_ms=bound)
                    for h in ("time.apple.com", "time.cloudflare.com")
                },
            )
            f.write(json.dumps(sample, separators=(",", ":")) + "\n")
    common = dict(token="t", slug="btc-updown-5m-300")
    records = [
        dict(
            kind="decision",
            recv_ns=400_000_000_000,
            action="intent",
            reason="signal",
            **common,
        ),
        dict(
            kind="fill",
            recv_ns=400_001_000_000,
            signal_recv_ns=400_000_000_000,
            side="BUY",
            price=".4",
            size="2",
            fee=".01",
            **common,
        ),
        dict(
            kind="fill",
            recv_ns=700_000_000_000,
            signal_recv_ns=699_000_000_000,
            side="BUY",
            price=".3",
            size="1",
            fee=".01",
            **common,
        ),
        dict(
            kind="realized",
            recv_ns=800_000_000_000,
            size="3",
            payout="3",
            net="1.88",
            **common,
        ),
    ]
    (ledger / "decisions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records)
    )
    r = clock.measure(
        run,
        dict(full_5m_windows_with_official_resolution=[common["slug"]]),
        dict(first_ws_ns=1_000_000, last_ws_ns=900_000_000_000),
        raw.parent,
    )
    assert r["observed_intent_with_binance"]
    assert r["windows"][common["slug"]] == {"binance": True, "ntp": "within"}
    assert r["outcome"]["all"]["realized_net_usd"] == "1.88"
    assert r["outcome"]["without_ntp_warnings"] == dict(
        decisions=1, intents=1, fills=1, realized_net_usd="1.19"
    )
    assert not r["continuous_no_intent_48h"]
    assert clock.ntp_status([0, 1_000_000], [1, 1], 0, 800_000) == "unknown"


def test_48_hours_must_fit_release_calendar_and_short_runs_are_not_added(monkeypatch):
    evidence = dict(reason="no_observed_live_intent")
    now = 10
    monkeypatch.setattr(legacy, "RELEASES", [now + legacy.BEFORE + 7700])
    assert legacy.capture_seconds(evidence, now) == 7570
    monkeypatch.setattr(legacy, "RELEASES", [])
    assert legacy.capture_seconds(evidence, now) == legacy.LONG_RUN_SECONDS
    assert (
        legacy.capture_seconds(dict(evidence, continuous_no_intent_48h=True), now)
        == legacy.RUN_SECONDS
    )
