from io import BytesIO

import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq  # noqa: E402
from latency.book_gate import hours  # noqa: E402
from latency.book_gate.test_frames import ASSET, MARKET, OTHER, row  # noqa: E402


def archive_rows():
    def observation(stamp, ordinal, bid, ask, kind="book"):
        return dict(row(stamp, ordinal, bid, ask, kind=kind), received_ms=stamp + 5)

    return pa.Table.from_pylist(
        [
            observation(-180_005, 0, ".1", ".12"),
            observation(-120_005, 1, ".4", ".42"),
            observation(40_000, 2, ".48", ".50"),
            observation(46_000, 3, ".48", ".50", kind="best_bid_ask"),
            observation(641_000, 4, ".48", ".50", kind="best_bid_ask"),
            observation(hours.HOUR + 612_000, 5, ".80", ".82"),
        ]
    )


def test_received_seed_and_cutoff():
    table, seed, first = hours.causal_window(archive_rows(), 0, "13")
    assert seed == -120_000 and first == -180_000
    assert table["row_ordinal"].to_pylist() == [1, 2, 3, 4]
    # A later full snapshot cannot supply initial coverage.
    selected = archive_rows().slice(2)
    _, seed, first = hours.causal_window(selected, 0, "13")
    assert seed is None and first == 40_005


def test_real_seed_and_canonical_map_drive_same_rule_as_capture():
    meta = dict(
        market_id="m",
        game_id="g",
        start_ms=0,
        tokens=["24", "13"],
        qualifying=True,
        slug="nhl-m",
        delay_s=1,
        fee_rate=0.05,
    )
    canon = dict(canonical_token=ASSET, complement_token=OTHER)
    result = hours.mark_game(meta, MARKET, canon, archive_rows(), 0)
    assert result["initial_book"]
    assert (result["rows"], result["events"], result["filled"], result["valued"]) == (
        3,
        1,
        1,
        1,
    )
    assert result["net_mid_usd"] == pytest.approx(-0.18)
    with pytest.raises(ValueError, match="does not agree"):
        hours.mark_game(
            dict(meta, tokens=["99", "13"]), MARKET, canon, archive_rows(), 0
        )


def parquet(table):
    buf = BytesIO()
    pq.write_table(table, buf, row_group_size=2)
    return pq.ParquetFile(pa.BufferReader(buf.getvalue()))


def test_provenance_join_rejects_different_physical_order():
    lean = pa.table(
        {
            "timestamp": pa.array([1, 2], type=pa.timestamp("ms", tz="UTC")),
            "recv_lag_ms": [1, 2],
            "row_ordinal": [50, 51],
        }
    )
    good = pa.table({"row_ordinal": [50, 51], "sequence": [22, 13]})
    selection = [(0, pa.array([1]))]
    [chosen] = hours.select_pair(parquet(lean), parquet(good), selection)
    assert chosen["received_ms"].to_pylist() == [4]
    assert chosen["sequence"].to_pylist() == [13]
    bad = good.set_column(0, "row_ordinal", pa.array([51, 50]))
    with pytest.raises(ValueError, match="ordinal mismatch"):
        hours.select_pair(parquet(lean), parquet(bad), selection)


def test_gate_does_not_pass_on_partial_hours_or_partial_evidence():
    a = {
        "markets": {"c": {"market_id": "7"}},
        "archive_hours": {h: ["c"] for h in hours.HOURS},
    }
    reports = {}
    for i, h in enumerate(hours.HOURS):
        n = 99 if i == 0 else 0
        reports[h] = dict(
            version=hours.VERSION,
            hour=h,
            markets=[{"market_id": "7", "rows": 10}],
            missing_initial=[],
            read_errors={},
            all_fills_valued=True,
            delta_mid_usd=0,
            totals=dict(
                events=n,
                filled=65 if i == 0 else 0,
                valued=65 if i == 0 else 0,
                event_bbo_matched=n,
                net_mid_usd=353 if i == 0 else 0,
            ),
        )
    assert hours.gate_summary({}, a)["comparison"] == "in_progress"
    assert hours.gate_summary(reports, a)["comparison"] == "reproduced"
    reports[h]["missing_initial"].append("market")
    assert hours.gate_summary(reports, a)["comparison"] == "incomplete"
    reports[h]["missing_initial"].clear()
    reports[h]["totals"]["net_mid_usd"] += 20
    assert hours.gate_summary(reports, a)["comparison"] == "mismatch"


def test_pacer_does_not_bank_stall_time(monkeypatch):
    import io

    size = 3 * 64 * 1024

    class Response(io.BytesIO):
        status = 200
        headers = {"Content-Length": str(size)}

    tick = [0.0]
    monkeypatch.setattr(hours.time, "monotonic", lambda: tick[0])
    monkeypatch.setattr(
        hours.time, "sleep", lambda duration: tick.__setitem__(0, tick[0] + duration)
    )
    monkeypatch.setattr(hours, "urlopen", lambda *a, **kw: Response(b"x" * size))
    reader = hours.PacedReader(1.5)
    monkeypatch.setattr(reader, "health", lambda: (False, 1.5))
    assert len(reader.fetch("https://example.net/archive", size)) == size
    assert tick[0] == pytest.approx(size / (1.5 * 1024**2))
    with pytest.raises(ValueError, match="positive"):
        hours.PacedReader(0)


def test_pause_closes_socket_and_resumes_exact_remaining_range(monkeypatch):
    import io

    size = 2 * 64 * 1024

    class Response(io.BytesIO):
        pass

    count = [0]
    paused = iter([False, False, True, False, False, False])

    def open_(req, **kw):
        n = count[0]
        count[0] += 1
        if n:
            assert req.headers["Range"] == f"bytes={size // 2}-"
        resp = Response(b"b" * (size // 2) if n else b"a" * size)
        resp.status = 206 if n else 200
        resp.headers = (
            {"Content-Range": f"bytes {size // 2}-{size - 1}/{size}"}
            if n
            else {"Content-Length": str(size)}
        )
        return resp

    monkeypatch.setattr(hours, "urlopen", open_)
    monkeypatch.setattr(hours.time, "sleep", lambda _: None)
    reader = hours.PacedReader()
    monkeypatch.setattr(reader, "health", lambda: (next(paused, False), 1.5))
    assert reader.fetch("https://example.net/archive", size) == b"a" * (
        size // 2
    ) + b"b" * (size // 2)
    assert count[0] == 2


def test_checkpoint_requires_checksum_input_identity_and_coverage(tmp_path):
    import json

    h = hours.HOURS[0]
    a = {"markets": {"c": {"market_id": "7"}}, "archive_hours": {h: ["c"]}}
    ident = {"hour": h, "source_hash": "test"}
    r = dict(
        version=hours.VERSION,
        hour=h,
        markets=[{"market_id": "7", "rows": 10}],
        missing_initial=[],
        read_errors={},
        all_fills_valued=True,
        delta_mid_usd=0,
        totals=dict(events=0, filled=0, valued=0, event_bbo_matched=0, net_mid_usd=0),
    )
    p = tmp_path / "checkpoint.json"
    assert hours.checkpoint(p, ident, a) is False
    p.write_text(json.dumps(hours.seal(r, ident)))
    assert hours.checkpoint(p, ident, a) is True
    with pytest.raises(ValueError, match="unverified"):
        hours.checkpoint(p, dict(ident, source_hash="changed"), a)
    p.write_text(json.dumps({**hours.seal(r, ident), "read_errors": {"m": "a"}}))
    with pytest.raises(ValueError, match="unverified"):
        hours.checkpoint(p, ident, a)
    p.write_text(json.dumps(hours.seal(dict(r, missing_initial=["m"]), ident)))
    with pytest.raises(ValueError, match="incomplete coverage"):
        hours.checkpoint(p, ident, a)
