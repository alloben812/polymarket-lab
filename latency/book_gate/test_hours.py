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


def test_cutoff_uses_first_move_ns_and_report_counts_exclusions():
    start = hours.ms(hours.HOURS[0])
    origin = start * 1_000_000
    edges = [
        (-1, False),
        (39_999_999_999, False),
        (40_000_000_000, True),
        (2_999_999_999_999, True),
        (3_000_000_000_000, False),
        (3600_000_000_000, False),
    ]
    events = [
        dict(t0_ns=origin + dt, det_ns=origin + dt + 3_000_000_000, primary=p)
        for dt, p in edges
    ]
    kept, counters = hours.primary_window(events, start)
    assert kept == events[2:4]
    assert counters == {"before_40s": 1, "accepted": 2, "at_or_after_3000s": 1}
    with pytest.raises(ValueError, match="cutoff differs"):
        hours.primary_window([dict(events[2], primary=False)], start)


def test_hour_extended_seed_changes_coverage_without_reusing_signed_hour():
    key = "0x" + MARKET.hex()
    h = hours.HOURS[0]
    start = hours.ms(h)
    snapshots = [
        row(start - 3_610_005, 1, ".40", ".42"),
        row(start - 60_005, 2, ".40", ".42", kind="best_bid_ask"),
        row(start + 40_000, 3, ".48", ".50"),
        row(start + 46_000, 4, ".48", ".50", kind="best_bid_ask"),
        row(start + 641_000, 5, ".48", ".50", kind="best_bid_ask"),
    ]
    tbl = pa.Table.from_pylist(
        [dict(r, received_ms=r["timestamp"] + 5) for r in snapshots]
    )
    canon = pa.Table.from_pylist(
        [dict(market=MARKET, canonical_token=ASSET, complement_token=OTHER)]
    )
    meta = dict(
        market_id="m",
        game_id="g",
        start_ms=start,
        tokens=["24", "13"],
        qualifying=True,
        slug="nhl-m",
        delay_s=1,
        fee_rate=0.05,
    )
    universe = dict(hours={h: [key]}, markets={key: meta})

    class Fixtures:
        bytes = 0

        def __init__(self):
            self.requested = []

        def canonical(self, doc):
            return canon

        def hour(self, label, cids):
            assert cids == [MARKET]
            self.requested.append(label)
            begin = hours.ms(label)
            selected = tbl.filter(
                hours.pc.and_(
                    hours.pc.greater_equal(tbl["received_ms"], begin),
                    hours.pc.less(tbl["received_ms"], begin + hours.HOUR),
                )
            )
            return (selected if len(selected) else None), dict(
                hour=label.replace("T", "/"),
                generation="fixture-generation",
                layout_check="PASS",
                layout_split={"parts": {"sports": 1}},
                files=[
                    dict(
                        file=f"{label}.sports.parquet", role="lean", category="sports"
                    ),
                    dict(
                        file=f"{label}.sports.provenance.parquet",
                        role="provenance",
                        category="sports",
                    ),
                ],
            )

    source = Fixtures()
    baseline = hours.run_hour(h, universe, source)
    assert (
        baseline["missing_initial"] == ["nhl-m"] and baseline["totals"]["events"] == 0
    )
    source = Fixtures()
    extended = hours.run_hour(h, universe, source, max_extra_hours=3)
    assert extended["version"] == hours.HISTORY_VERSION
    assert source.requested == [hours.nearby(h, n) for n in (-1, 0, 1, -2)]
    assert extended["opening_audit"]["recovered_markets"] == 1
    assert extended["missing_initial"] == [] and extended["missing_warmup"] == []
    assert extended["totals"]["events"] == extended["totals"]["filled"] == 1
    assert extended["cutoff"] == {
        "before_40s": 0,
        "accepted": 1,
        "at_or_after_3000s": 0,
    }

    flipped = pa.Table.from_pylist(
        [dict(market=MARKET, canonical_token=OTHER, complement_token=ASSET)]
    )

    class Switched(Fixtures):
        def canonical(self, doc):
            # The suffix used for exits has different canonical provenance.
            return (
                flipped
                if doc["hour"] == hours.nearby(h, 1).replace("T", "/")
                else canon
            )

    # Materialize an observed suffix row without changing the target events.
    tail = tbl.slice(0, 1).set_column(
        tbl.column_names.index("received_ms"),
        "received_ms",
        pa.array([start + hours.HOUR + 1], type=tbl["received_ms"].type),
    )
    tbl = pa.concat_tables([tbl, tail])
    mismatch = hours.run_hour(h, universe, Switched(), max_extra_hours=1)
    assert (
        "canonical pair unavailable or inconsistent" in mismatch["read_errors"]["nhl-m"]
    )
    assert mismatch["totals"]["events"] == 0


def test_history_series_is_immutable_and_never_inherits_baseline_hours(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.setattr(hours, "OUT", tmp_path)
    key = "cid"
    a = dict(
        hours={h: [key] for h in hours.HOURS},
        archive_hours={h: [key] for h in hours.HOURS},
        markets={key: {"market_id": "7"}},
    )
    spec = hours.history_spec(a, 1, 2, {"scorer": "aa"})
    first, second = hours.HOURS[:2]

    def report(h):
        return dict(
            version=hours.HISTORY_VERSION,
            hour=h,
            warmup_hours=1,
            max_extra_hours=2,
            markets=[{"market_id": "7", "rows": 10}],
            missing_initial=[],
            missing_warmup=[],
            read_errors={},
            all_fills_valued=True,
            delta_mid_usd=0,
            totals=dict(
                events=0, filled=0, valued=0, event_bbo_matched=0, net_mid_usd=0
            ),
        )

    # Existing evidence in the baseline folder has a different schema and stays separate.
    original = json.dumps(dict(report(first), version=hours.VERSION))
    (tmp_path / (first + ".json")).write_text(original)
    folder = hours.reserve_series(spec)
    signed = hours.seal(report(second), spec["identity_by_hour"][second])
    (folder / (second + ".json")).write_text(json.dumps(signed))
    assert hours.load_series(folder.name) == (folder, spec)
    result = hours.summary({"markets": {}}, folder, spec)
    assert (
        result["hours_computed"] == 1
        and result["per_hour"][0]["hour"] == second
        and result["gaps"] == {}
    )
    assert hours.summary(a)["per_hour"][0]["hour"] == first
    assert (tmp_path / (first + ".json")).read_text() == original
    different = hours.history_spec(a, 1, 3, {"scorer": "aa"})
    assert (
        hours.reserve_series(different) != folder
        and hours.summary(a, hours.series_dir(different), different)["hours_computed"]
        == 0
    )
    (folder / "run.json").write_text(json.dumps(different))
    with pytest.raises(ValueError, match="different inputs"):
        hours.reserve_series(spec)
    with pytest.raises(ValueError, match="does not match"):
        hours.load_series(folder.name)


def test_causal_window_drops_same_tick_rows_preceding_latest_full_seed():
    start = hours.ms(hours.HOURS[0])
    packet = [row(start - 150005, i, ".4", ".5") for i in range(1, 4)]
    packet[0].update(event_type="best_bid_ask", sequence=6)
    packet[1].update(sequence=8)
    packet[2].update(event_type="best_bid_ask", sequence=9)
    table = pa.Table.from_pylist(
        [dict(r, received_ms=r["timestamp"] + 5) for r in packet]
    )
    cut, seed, first = hours.causal_window(table, start, "13")
    assert first == seed == start - 150000
    assert cut["sequence"].to_pylist() == [8, 9]


def test_corrupt_canonical_full_snapshot_is_rejected_before_scoring():
    from decimal import Decimal

    rows = archive_rows().to_pylist()
    rows[1]["bids"].append({"price": Decimal(".4"), "size": Decimal("15")})
    with pytest.raises(ValueError, match="invalid bids depth"):
        hours.mark_game(
            dict(
                market_id="m",
                game_id="g",
                start_ms=0,
                tokens=["24", "13"],
                qualifying=True,
                slug="nhl-m",
            ),
            MARKET,
            dict(canonical_token=ASSET, complement_token=OTHER),
            pa.Table.from_pylist(rows),
            0,
        )


def test_installed_launchd_args_dispatch_only_the_original_baseline(
    monkeypatch, tmp_path
):
    import sys

    calls = []
    monkeypatch.setattr(hours, "OUT", tmp_path)
    monkeypatch.setattr(hours, "resume_baseline", lambda args: calls.append(args))
    monkeypatch.setattr(
        sys, "argv", ["hours", "--mib-s", "1.5", "--hour", hours.HOURS[1]]
    )
    hours.main()
    assert len(calls) == 1 and calls[0].hour == [hours.HOURS[1]]
    assert calls[0].history_hours is None

    monkeypatch.setattr(sys, "argv", ["hours", "--retry-problems"])
    with pytest.raises(SystemExit) as err:
        hours.main()
    assert err.value.code == 2 and len(calls) == 1


def test_frozen_baseline_resume_preserves_partial_evidence_and_rejects_tampering(
    tmp_path, monkeypatch, capsys
):
    import json

    first, second = hours.HOURS[1:3]
    universe = {
        "markets": {"cid": {"market_id": "42"}},
        "archive_hours": {h: ["cid"] for h in (first, second)},
        "hours": {h: ["cid"] for h in (first, second)},
    }
    code = {"historical scorer": "fixture"}
    monkeypatch.setattr(hours, "BASELINE_CODE_HASH", hours.json_hash(code))
    result = dict(
        version=hours.VERSION,
        hour=first,
        warmup_hours=1,
        read_errors={},
        markets=[{"market_id": "42", "rows": 3}],
        missing_initial=["nhl-m"],
        all_fills_valued=True,
        delta_mid_usd=0,
        totals=dict(events=0, filled=0, valued=0, event_bbo_matched=0, net_mid_usd=0),
    )
    signed = hours.seal(result, hours.identity(first, universe, 1, code))
    path = tmp_path / (first + ".json")
    before = json.dumps(signed)
    path.write_text(before)
    assert hours.baseline_pending((first, second), tmp_path, universe, 1) == [second]
    assert "retained with unresolved evidence" in capsys.readouterr().out
    assert path.read_text() == before
    path.write_text(json.dumps({**signed, "missing_initial": []}))
    with pytest.raises(ValueError, match="damaged inputs"):
        hours.baseline_pending((first, second), tmp_path, universe, 1)


@pytest.mark.parametrize(
    "options",
    [
        [],
        ["--baseline"],
        ["--retry-problems", "--history-hours", "1"],
    ],
)
def test_closed_gate_prevents_any_archive_worker(
    options, tmp_path, monkeypatch, capsys
):
    import sys

    monkeypatch.setattr(hours, "OUT", tmp_path)
    (tmp_path / "closed.json").write_text('{"state":"closed_after_first_hour"}')
    monkeypatch.setattr(
        sys, "argv", ["hours", "--universe", str(tmp_path / "absent"), *options]
    )
    with pytest.raises(SystemExit) as exit_info:
        hours.main()
    assert exit_info.value.code == 0
    assert "closed after the accepted first hour" in capsys.readouterr().err

    monkeypatch.setattr(sys, "argv", ["hours", "--summary"])
    monkeypatch.setattr(hours, "summary", lambda *_: {"retained": True})
    hours.main()
    output = capsys.readouterr().out
    assert '"retained": true' in output and "closed_after_first_hour" in output
