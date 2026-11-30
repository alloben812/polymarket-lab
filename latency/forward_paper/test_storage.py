import gzip
import json
import sqlite3
import zlib

import pytest
import zstandard

from latency.forward_paper.storage import MINUTE as M, measure, utc_ms


@pytest.fixture
def data(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for minute in range(5, 25):
        (raw / f"{minute}.4000.jsonl.gz").write_bytes(
            gzip.compress(b'{"type":"market"}\n')
        )
    with sqlite3.connect(tmp_path / "decisions.sqlite") as db:
        db.execute("CREATE TABLE paper_records (td INTEGER, body BLOB)")
        db.execute("CREATE TABLE paper_pending (row TEXT)")
    return tmp_path


def record(db, td, kind="decision", lane="paper", status="filled"):
    body = json.dumps(
        {"type": kind, "t_d": td, "lane": lane, "status": status}
    ).encode()
    db.execute("INSERT INTO paper_records VALUES(?,?)", (td, zlib.compress(body)))


def test_file_union_evaluates_both_decision_horizons_and_counts_gaps(data):
    extra = data / "raw/20.5000.jsonl.gz"
    extra.write_bytes(gzip.compress(b'{"type":"gap","stream":"book"}\n'))
    with sqlite3.connect(data / "decisions.sqlite") as db:
        # Both events touch exactly the first minute. An event at the right
        # edge leaves only the last minute in its one-minute lookback.
        record(db, 5 * M)
        record(db, 5 * M + 1)
        record(db, 25 * M - 1)
        record(db, 25 * M)
        record(db, 22 * M, "paper_delay_diagnostic", "lag_2s")
        record(db, 22 * M, "gap")
    result = measure(data, 20 * M, 24 * M, 5 * M, 25 * M, 30 * M)
    assert result["decision_horizon_time_complete"]
    assert result["decision_horizon_missing_raw_minutes"] == 0
    assert result["finalized_paper_decisions_touching_period"] == 3
    assert result["raw_gap_markers"] == 1
    assert result["raw_gap_markers_by_stream"] == {"book": 1}
    assert result["identified_sessions"] == 2
    sizes = [
        p.stat().st_size for m in (20, 23) for p in (data / "raw").glob(f"{m}.*.gz")
    ]
    assert result["retained_gzip_files_for_observed_decisions"] == len(sizes)
    assert result["retained_gzip_bytes_for_observed_decisions"] == sum(sizes)
    assert (
        result["retained_fraction_of_present_bytes"]
        == sum(sizes) / result["gzip_bytes"]
    )


def test_no_decisions_is_distinct_from_unknown_horizon_and_pending(data):
    complete = measure(data, 20 * M, 24 * M, 5 * M, 25 * M, 30 * M)
    assert complete["decision_horizon_time_complete"]
    assert complete["finalized_paper_decisions_touching_period"] == 0
    assert complete["retained_fraction_of_present_bytes"] == 0
    assert complete["latency_data_limit_bytes"] == 50_000_000_000
    assert complete["forward_recorder_stop_at_latency_data_bytes"] == 48_500_000_000
    assert complete["recorder_minimum_free_bytes"] == 1_000_000_000
    (data / "raw/21.4000.jsonl.gz").unlink()
    with sqlite3.connect(data / "decisions.sqlite") as db:
        db.execute(
            "INSERT INTO paper_pending VALUES(?)", ('{"lane":"paper","t_d":1300000}',)
        )
    partial = measure(data, 20 * M, 24 * M, 6 * M, 25 * M, 25 * M)
    assert not partial["decision_horizon_time_complete"]
    assert partial["pending_paper_decisions_in_query"] == 1
    assert partial["minutes_present"] == 3
    assert len(partial["missing_raw_minutes_utc"]) == 1


def test_reject_open_minute_or_unzoned_timestamp(data):
    with pytest.raises(ValueError, match="unsealed"):
        measure(data, 20 * M, 25 * M, 5 * M, 25 * M, 25 * M)
    with pytest.raises(ValueError, match="UTC"):
        utc_ms("2026-11-30T16:20:00")


@pytest.mark.parametrize("source_codec", ["gzip", "zstd"])
def test_codec_models_preserve_each_file_including_appended_frames(data, source_codec):
    arrow = pytest.importorskip("pyarrow")
    if arrow.__version__ != "20.0.0":
        pytest.skip("pinned codec comparison uses pyarrow 20.0.0")
    path = data / "raw/20.4000.jsonl.gz"
    first = gzip.decompress(path.read_bytes())
    second = b'{"type":"binance","id":4}\n'
    if source_codec == "zstd":
        path.unlink()
        path = path.with_suffix(".zst")
        original = zstandard.compress(first) + zstandard.compress(second)
    else:
        original = path.read_bytes() + gzip.compress(second)
    path.write_bytes(original)
    result = measure(data, 20 * M, 21 * M, 5 * M, 22 * M, 30 * M, compare_codecs=True)
    raw = first + second
    assert result["lossless_files_verified_per_codec"] == 1
    assert result["modeled_codec_bytes_for_period"] == {
        "gzip6": len(gzip.compress(raw, compresslevel=6, mtime=0)),
        **{
            f"zstd{n}": len(arrow.Codec("zstd", compression_level=n).compress(raw))
            for n in (9, 12)
        },
    }
    assert path.read_bytes() == original


def test_mixed_archive_counts_bytes_once_across_sessions(data):
    old = data / "raw/20.4000.jsonl.gz"
    original = old.read_bytes()
    extra = data / "raw/20.5000.jsonl.zst"
    extra.write_bytes(zstandard.compress(b'{"type":"gap","feed":"market"}\n'))
    with sqlite3.connect(data / "decisions.sqlite") as db:
        record(db, 20 * M)
    result = measure(data, 20 * M, 21 * M, 5 * M, 22 * M, 30 * M)
    total = len(original) + extra.stat().st_size
    assert result["minutes_present"] == 1 and result["identified_sessions"] == 2
    assert (
        result["compressed_files"]
        == result["retained_compressed_files_for_observed_decisions"]
        == 2
    )
    assert (
        result["compressed_bytes"]
        == result["retained_compressed_bytes_for_observed_decisions"]
        == total
    )
    assert (
        result["gzip_bytes"]
        == result["retained_gzip_bytes_for_observed_decisions"]
        == len(original)
    )
    assert result["zstd_bytes"] == extra.stat().st_size
    assert result["raw_gap_markers"] == 1
    duplicate = data / "raw/20.4000.jsonl.zst"
    duplicate.write_bytes(extra.read_bytes())
    with pytest.raises(ValueError, match="duplicate"):
        measure(data, 20 * M, 21 * M, 5 * M, 22 * M, 30 * M)


def test_old_policy_and_ticket_retention_are_reported_separately(data):
    with sqlite3.connect(data / "decisions.sqlite") as db:
        for state in ("not_by_book", "not_by_price", "filled", "missed", "below_min"):
            record(db, 5 * M, status=state)
    primary = measure(data, 20 * M, 24 * M, 5 * M, 25 * M, 30 * M)
    old = measure(data, 20 * M, 24 * M, 5 * M, 25 * M, 30 * M, decision_scope="all")
    assert primary["decisions_selecting_protected_minutes"] == 3
    assert old["decisions_selecting_protected_minutes"] == 5
    assert primary["finalized_paper_decisions_touching_period"] == 5
    assert primary["policy_files_by_retention_reason"] == {"first_14_days": 4}
    assert primary["minimum_full_retention_days"] == 14
    assert primary["daily_alert_threshold_bytes"] == 3_000_000_000
    assert primary["full_day_paper_bytes_over_threshold"] is None


def test_protected_release_minutes_survive_beyond_fourteen_days(data, monkeypatch):
    import latency.forward_paper.storage as storage

    monkeypatch.setattr(storage, "PROTECTED", [(21 * 60, 22 * 60)])
    report = measure(data, 20 * M, 23 * M, 5 * M, 24 * M, 16 * 24 * 60 * M)
    assert report["policy_files_by_retention_reason"] == {
        "release_window": 1,
        "requires_verification_before_removal": 2,
    }
