from collections import Counter
import json

import pytest
import zstandard

from .paper_rate_check import (
    HOUR,
    MIDNIGHT,
    MINUTE,
    TARGETS,
    age_band,
    archive_pages,
    day_totals,
    model_rate,
    observed,
    record_series,
)


@pytest.mark.parametrize(
    "age,expected",
    [
        (0, "0–2h"),
        (2 * HOUR - 1, "0–2h"),
        (2 * HOUR, "2–6h"),
        (6 * HOUR, "6–24h"),
        (24 * HOUR, "1–3d"),
        (72 * HOUR, "≥3d"),
        (-1, "unknown"),
    ],
)
def test_age_limits(age, expected):
    assert age_band(100 * HOUR, 100 * HOUR - age) == expected
    assert age_band(100 * HOUR, None) == "unknown"


def test_same_minute_conflict_and_cross_midnight_config():
    cid = next(iter(TARGETS))
    tick = MIDNIGHT
    base = tick * MINUTE
    old_row = {
        "total_daily_rate": 100,
        "rewards_config": [
            {"start_date": "2026-11-30", "end_date": "2026-11-30", "rate_per_day": 100},
            {"start_date": "2026-12-01", "end_date": "2500-01-01", "rate_per_day": 1},
        ],
    }
    pages = {cid: [("current", base - 1, old_row)]}
    assert observed(pages, cid, tick, base, tick - 1)["rate"] == 1
    pages = {
        cid: [
            ("current", base + 100, old_row),
            ("multi", base + 30_001, old_row),
        ]
    }
    assert observed(pages, cid, tick, base + 30_000, tick)["rate"] == 100
    assert observed(pages, cid, tick, base + 31_000, tick)["rate"] is None
    assert observed({}, cid, tick, base, tick)["rate"] is None
    pages[cid].append(("current", base + 99, dict(old_row, total_daily_rate=80)))
    assert observed(pages, cid, tick, base + 30_000, tick)["rate"] is None


def test_source_packets_and_receipt(tmp_path):
    cid = next(iter(TARGETS))
    minute = MIDNIGHT
    (tmp_path / "minutes").mkdir()
    (tmp_path / "slots").mkdir()
    assert archive_pages(tmp_path, minute) == {}
    row = {"condition_id": cid, "total_daily_rate": 2, "rewards_config": []}
    packets = [
        {"type": "start", "minute": minute},
        {"type": "current", "received_ms": minute * MINUTE + 1, "configs": [row]},
        {"type": "gamma", "markets": []},
    ]
    buf = "".join(json.dumps(p, separators=(",", ":")) + "\n" for p in packets)
    compressed = zstandard.ZstdCompressor().compress(buf.encode())
    (tmp_path / "minutes" / f"{minute}.jsonl.zst").write_bytes(compressed)
    receipt = tmp_path / "slots" / f"{minute}.json"
    receipt.write_text(json.dumps({"minute": minute, "bytes": len(compressed)}))
    assert archive_pages(tmp_path, minute) == {
        cid: [("current", minute * MINUTE + 1, row)]
    }
    receipt.write_text(json.dumps({"minute": minute, "bytes": 1}))
    with pytest.raises(ValueError, match="mismatch"):
        archive_pages(tmp_path, minute)


def test_per_market_day_threshold_and_missing():
    assert model_rate({"share": None}, 10) is None
    assert model_rate({"share": 0.5}, None) is None
    assert model_rate({"share": 0}, None) == 0
    assert model_rate({"share": 0.5}, 1440) == 0.5
    day = day_totals(
        {
            ("d1", "a"): Counter(gross=0.9, known=1, unknown=1),
            ("d2", "a"): Counter(gross=0.9, known=2),
            ("d2", "b"): Counter(gross=1, known=1),
        }
    )
    assert day["d1"]["provisional_floor"] == 0 and day["d1"]["unknown"] == 1
    assert day["d2"]["provisional_floor"] == 1 and day["d2"]["gross"] == 1.9


def test_rate_series_preserves_gap():
    series = []
    for tick, rate in [(MIDNIGHT, 100), (MIDNIGHT + 1, 100), (MIDNIGHT + 3, 100)]:
        record_series(series, tick, rate)
    assert [(s["start"][11:], s["end"][11:]) for s in series] == [
        ("00:00Z", "00:02Z"),
        ("00:03Z", "00:04Z"),
    ]
