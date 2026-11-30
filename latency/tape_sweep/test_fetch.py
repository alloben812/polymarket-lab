import gzip
import json
import sqlite3
from datetime import datetime, timezone

import pytest

from latency.tape_sweep import fetch, finalize


CID = "0x" + "a" * 64


def row(timestamp, size=2):
    return {
        "timestamp": timestamp,
        "condition_id": CID,
        "side": "BUY",
        "outcome_index": 0,
        "size": size,
        "price": 0.7,
        "proxy_wallet": "0x" + "b" * 40,
        "token_id": "11",
        "transaction_hash": "tx-" + str(timestamp),
    }


def page(*rows, cursor=None):
    return {
        "data": list(rows),
        "pagination": {"has_more": cursor is not None, "next_cursor": cursor},
    }


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    d = fetch.connection()
    with d:
        d.execute("INSERT INTO markets(cid, family, rank) VALUES (?, 'foo', 1)", (CID,))
    yield d
    d.close()


def apply(db, raw):
    market = db.execute("SELECT * FROM markets WHERE cid=?", (CID,)).fetchone()
    with db:
        fetch.record_page(db, market, raw, b"x" * 16)


@pytest.mark.parametrize(
    "key,value",
    [
        ("condition_id", "wrong"),
        ("side", ""),
        ("outcome_index", 3),
        ("timestamp", None),
        ("size", 0),
        ("price", 1.5),
    ],
)
def test_invalid_response_cannot_advance(db, key, value):
    r = row(100)
    r[key] = value
    with pytest.raises((fetch.EvidenceError, ValueError)):
        apply(db, page(r))
    assert fetch.status(db)["pages"] == 0


def test_exhaust_cursor_before_accepting_and_keep_protocol_limit(
    db, tmp_path, monkeypatch
):
    monkeypatch.setattr(fetch, "RETAIN", 2)
    apply(db, page(row(100), row(99), cursor="page1"))
    st = fetch.status(db)
    assert st["complete"] == 0 and st["rows_seen"] == 2
    with pytest.raises(ValueError, match="incomplete"):
        finalize.export_tapes(
            db, [{"cid": CID, "fam": "foo", "rank": 1}], tmp_path / "export"
        )
    apply(db, page(row(98)))
    finalize.export_tapes(
        db, [{"cid": CID, "fam": "foo", "rank": 1}], tmp_path / "export"
    )
    compact = json.loads(
        gzip.decompress((tmp_path / "export" / (CID + ".jsonl.gz")).read_bytes())
    )
    assert [r[0] for r in compact] == [99, 100]
    assert all("0x" not in r[5] for r in compact)
    m = json.loads((tmp_path / "export" / "status.jsonl").read_text())
    assert m["truncated"] is True and m["rows"] == 2 and m["usd"] == 2.8
    assert fetch.status(db)["complete"] == 1 and fetch.status(db)["rows_seen"] == 3


def test_cursor_cycle_page_repeat_and_time_reversal(db):
    apply(db, page(row(100), cursor="next"))
    for p, exc in [
        (page(row(99), cursor="next"), fetch.EvidenceError),
        (page(row(100)), sqlite3.IntegrityError),
        (page(row(101)), fetch.EvidenceError),
    ]:
        with pytest.raises(exc):
            apply(db, p)
    assert fetch.status(db)["complete"] == 0 and fetch.status(db)["pages"] == 1


def test_ambiguous_fill_fields_do_not_remove_genuine_identical_prints(db):
    apply(db, page(row(100), row(100)))
    st = fetch.status(db)
    assert st["rows_seen"] == 2 and st["indistinguishable_rows"] == 1


def test_protected_windows_and_retry_after():
    t = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc).timestamp()
    assert fetch.exclusion_until(t - 610, 20) > t + 600
    assert fetch.exclusion_until(t + 601) == 0
    assert fetch.retry_after({"Retry-After": "2"}, 0) == 60
    assert fetch.retry_after({"Retry-After": "Thu, 01 Jan 1970 00:02:00 GMT"}, 0) == 120


def test_shared_http_cooldown_and_slow_refusal(db, monkeypatch):
    monkeypatch.setattr(fetch.time, "time", lambda: 100.0)
    assert fetch.reserve(db, "c7") == 100
    assert fetch.get(db, "last_sent") is None
    for gap in (2, 4, 8):
        fetch.refusal(db, 429, {"Retry-After": "120"})
        assert float(fetch.get(db, "not_before")) == 220
        assert float(fetch.get(db, "gap")) == gap
        assert fetch.get(db, "stop") is None
    fetch.refusal(db, 429, {})
    assert "429" in fetch.get(db, "stop")
    with pytest.raises(fetch.EvidenceError):
        fetch.reserve(db)


def test_original_metadata_is_complete_and_id_matched():
    sample = [{"cid": CID, "fam": "economics", "rank": 1, "slug": "m", "part": "late"}]
    uni = {
        "markets": 200,
        "families": {"economics": {"markets": 200, "volume": 500, "sample_markets": 1}},
    }
    assert finalize.checked_metadata(sample, {CID: [0, 1]}, uni)[0]["op"] == [0, 1]
    with pytest.raises(ValueError, match="match|cover"):
        finalize.checked_metadata(sample, {"other": [0, 1]}, uni)
    with pytest.raises(ValueError, match="prices"):
        finalize.checked_metadata(sample, sample, uni)


def test_frozen_calculators_run_offline_on_synthetic_tape(db, tmp_path):
    import subprocess
    import sys

    rows = [row(t) for t in [2000, 1600, 1012, 1011, 1000, 998, 997, 996, 995, 994]]
    for trade in rows:
        trade["price"] = 0.7 if trade["timestamp"] >= 1000 else 0.5
    apply(db, page(*rows))
    sample = [
        {
            "cid": CID,
            "fam": "economics",
            "rank": 1,
            "slug": "synthetic",
            "vol": 150,
            "part": "late",
            "op": [1, 0],
            "event": "unit",
            "feeRate": 0.05,
        }
    ]
    tapes = tmp_path / "tapes"
    finalize.export_tapes(db, sample, tapes)
    fetch.atomic_json(tmp_path / "sample.json", sample)
    fetch.atomic_json(
        tmp_path / "universe.json",
        {
            "markets": 200,
            "volume": 2000,
            "families": {"economics": {"markets": 200, "volume": 2000}},
        },
    )
    input_args = [
        [tmp_path / "sample.json", tapes, tmp_path / "events.gz"],
        [tmp_path / "sample.json", tapes, tmp_path / "events.gz", tmp_path],
        [tmp_path],
    ]
    for name, args in zip(finalize.SCRIPTS, input_args):
        script = tmp_path / name
        script.write_bytes(fetch.blob(name))
        subprocess.run(
            [sys.executable, "-I", str(script), *map(str, args)],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )
    r = json.loads((tmp_path / "families.json").read_text())[0]
    assert r["family"] == "economics" and r["markets"] == 1 and r["rows"] == len(rows)
    assert "Table B" in (tmp_path / "tables.md").read_text()


def test_scaled_family_column_keeps_negative_values_and_unknown_denominator():
    def row(family):
        return dict(
            family=family,
            volume_in_family=100,
            stale_usd_after5s=1000,
            stale_profit_after5s=65,
            sims={
                f"{s}|5|50|1": {"pnl": v}
                for s, v in zip(("UB", "R1", "R2"), (26, -38, 0))
            },
        )

    result = finalize.scaled_table(
        [row("one"), row("two")], [{"fam": "one", "vol": 25}]
    )
    assert (
        "| one | 25.00% | 77.78 | 311.11 | 5.06 | 20.22 | 2.02 | 8.09 | -2.96 | -11.82 | 0.00 | 0.00 |"
        in result
    )
    assert "| two | — | 77.78 | — | 5.06 | — |" in result


def test_shared_fast_rate_fifo_reclaims_stale_waiters_and_preserves_refusal(
    db, monkeypatch
):
    clock = 100.0
    slept = []

    def sleep(delta):
        nonlocal clock
        slept.append(delta)
        clock += delta

    monkeypatch.setattr(fetch.time, "time", lambda: clock)
    monkeypatch.setattr(fetch.time, "sleep", sleep)
    fetch.adopt_shared_rate(db)
    with db:
        db.execute("INSERT INTO wire_waiters VALUES('crashed',99,99)")
    fetch.reserve(db, "c8")
    assert clock > 104
    for name in ["c7", "c8-full", "c8"] * 25:
        fetch.reserve(db, name)
    stats = fetch.wire_stats(db)
    assert stats["sample_requests"] == 64 and stats["max_per_rolling_s"] == 5
    assert set(stats["consumers"]) == {"c8", "c8-full", "c7"}
    assert stats["min_spacing_s"] == pytest.approx(fetch.MIN_WIRE_GAP)
    fetch.refusal(db, 429, {"Retry-After": "130"})
    deadline = float(fetch.get(db, "not_before"))
    fetch.adopt_shared_rate(db)
    assert fetch.gap_seconds(db) == 2 * fetch.MIN_WIRE_GAP and deadline >= clock + 130
    assert fetch.reserve(db, "c7") >= deadline
    assert len(slept) > 0


def test_policy_upgrade_preserves_existing_shared_sanctions(db):
    with db:
        fetch.put(db, "gap", 2)
        fetch.put(db, "not_before", 10000)
        fetch.put(db, "total_429", 1)
    fetch.adopt_shared_rate(db)
    assert fetch.gap_seconds(db) == 2 and fetch.get(db, "not_before") == "10000"
