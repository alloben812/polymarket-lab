import json

import pytest

from latency.postgame import capture as c

CID = "0x" + "a" * 64
TOKENS = ["10001", "10002"]


def market(**extra):
    return {
        "condition_id": CID,
        "tokens": TOKENS,
        "outcomes": ["A", "B"],
        "family": "nba-ml",
        "sport": "nba",
        "event_id": "42",
        "start_ms": 100,
        "closed": False,
        "recordable": True,
        "eligible": True,
        "tick_size": "0.001",
        **extra,
    }


def catalogue(*markets):
    return dict(schema_version=1, observed_ms=200, markets=list(markets))


def test_complete_depth_both_outcomes_and_print_identity():
    _, idx = c.catalog(catalogue(market()))

    def msg(kind, **kw):
        return dict(event_type=kind, market=CID, timestamp="1234", **kw)

    books = [
        msg(
            "book",
            asset_id=t,
            bids=[dict(price="0.990", size="237"), dict(price="0.995", size="14")],
            asks=[],
            tick_size="0.001",
        )
        for t in TOKENS
    ]
    event = msg(
        "last_trade_price",
        asset_id=TOKENS[0],
        price="0.995",
        size="3",
        side="SELL",
        transaction_hash="0x" + "5" * 64,
        trade_id="123",
        address="unrelated",
    )
    events = list(c.normalized([*books, event], idx))
    assert [e["asset_id"] for e in events] == TOKENS + [TOKENS[0]]
    assert all(
        e["bids"] == [["0.99", "237"], ["0.995", "14"]] and e["asks"] == []
        for e in events[:2]
    )
    trade = events[-1]
    assert (
        trade["side"] == "SELL" and trade["size"] == "3" and trade["venue_ms"] == 1234
    )
    assert (
        len(trade["transaction_hash"]) == len(trade["trade_id"]) == 64
        and "address" not in trade
    )


def test_absolute_changes_resolution_and_tick():
    _, idx = c.catalog(catalogue(market()))
    payload = [
        dict(
            event_type="price_change",
            market=CID,
            price_changes=[
                dict(
                    asset_id=t,
                    price="0.995",
                    size="0",
                    side="BUY",
                    best_bid="0.99",
                    best_ask="1",
                )
                for t in TOKENS
            ],
        ),
        dict(
            event_type="tick_size_change",
            asset_id=TOKENS[0],
            old_tick_size="0.01",
            new_tick_size="0.001",
        ),
        dict(event_type="market_resolved", market=CID, winning_asset_id="888"),
        dict(event_type="market_resolved", market=CID, winning_asset_id=TOKENS[1]),
    ]
    r = list(c.normalized(payload, idx))
    assert [x["kind"] for x in r] == [
        "price_change",
        "price_change",
        "tick_size_change",
        "market_resolved",
    ]
    assert (
        r[0]["size"] == "0"
        and r[2]["new_tick_size"] == "0.001"
        and r[3]["winning_asset_id"] == TOKENS[1]
    )


def test_reader_is_ordered_sealed_and_rejects_damaged(tmp_path):
    s = c.Segment(tmp_path, 11)
    s.put(11, 1, [{"kind": "market"}, {"kind": "book"}])
    s.put(11, 2, [{"kind": "heartbeat"}])
    assert not s.path.exists()
    s.seal()
    rows = list(c.read_segment(s.path))
    assert [(r["recv_ns"], r["monotonic_ns"], r["frame_index"]) for r in rows] == [
        (11, 1, 0),
        (11, 1, 0),
        (11, 2, 1),
    ]
    b = s.path.read_bytes()
    s.path.write_bytes(b[: len(b) // 2])
    with pytest.raises((ValueError, c.zstandard.ZstdError)):
        list(c.read_segment(s.path))


def test_catalog_reload_source_clocks_future_market_and_settlement(
    tmp_path, monkeypatch
):
    r = c.Recorder(tmp_path)
    path = tmp_path / "catalog.json"
    real_clock = 10**18
    monkeypatch.setattr(c.time, "time_ns", lambda: real_clock)
    path.write_text(
        json.dumps(
            catalogue(market(recordable=False, watch_from_ms=real_clock // 10**6 + 2))
        )
    )
    r.refresh()
    assert not r.active
    real_clock += 3 * 10**6
    r.refresh()
    assert CID in r.active
    real_clock += 1
    path.write_text(
        json.dumps(
            catalogue(
                market(
                    closed=True, recordable=False, winner_token=TOKENS[1], closed_ms=750
                )
            )
        )
    )
    r.refresh()
    r.flush_controls(float("inf"))
    r.seal()
    rows = [x for f in sorted(r.folder.glob("*.jsonl.zst")) for x in c.read_segment(f)]
    assert [x["kind"] for x in rows] == ["market", "market", "settlement"]
    assert (
        rows[-1]["source_received_ms"] == 200
        and rows[-1]["closed_ms"] == 750
        and rows[-1]["winner_token"] == TOKENS[1]
    )
    assert not r.active


def test_no_raw_secrets_cross_asset_refused_and_gap(tmp_path):
    with pytest.raises(ValueError):
        c.catalog(catalogue(market(winning_asset_id="999")))
    r = c.Recorder(tmp_path)
    r.confirmed = 100
    r.seeded.update(TOKENS)
    r.subscribed.update(TOKENS)
    r.end_session("network_loss")
    [path] = r.folder.glob("*.jsonl.zst")
    [gap] = c.read_segment(path)
    assert gap["kind"] == "gap" and gap["since_ns"] == 100
    assert not r.seeded and not r.subscribed


def test_truncated_trailer_and_recovery_from_atomic_rename(tmp_path):
    folder = tmp_path / "segments"
    complete = c.Segment(folder, 11)
    complete.put(11, 3, [{"kind": "heartbeat"}])
    complete.seal()
    complete.path.rename(complete.partial)
    corrupt = c.Segment(folder, 12)
    corrupt.put(12, 4, [{"kind": "heartbeat"}])
    corrupt.seal()
    corrupt.partial.write_bytes(corrupt.path.read_bytes()[:-1])
    corrupt.path.unlink()
    rec = c.Recorder(tmp_path)
    assert list(c.read_segment(complete.path))[0]["recv_ns"] == 11
    assert rec.last_sealed == 11 and rec.segment_count == 1
    assert rec.partial == [corrupt.partial.with_suffix(".partial").name]


def test_disk_stop_and_macro_guard_before_connection(tmp_path, monkeypatch):
    rec = c.Recorder(tmp_path)
    monkeypatch.setattr(c, "exclusion_until", lambda now, safety: 123)
    assert rec.guard() == "protected_macro_window"
    monkeypatch.setattr(c, "exclusion_until", lambda now, safety: 0)
    monkeypatch.setattr(c, "allocated_bytes", lambda p: c.RECORDER_STOP)
    assert rec.guard() == "disk_guard"
    (tmp_path / "STOP").touch()
    assert rec.guard() == "operator_stop"


def test_reconnect_backoff_resets_only_after_sustained_wire_receipts(
    tmp_path, monkeypatch
):
    rec = c.Recorder(tmp_path)
    rec.active = {CID: market()}
    clock_ns = 1_000 * c.S
    waits = []
    # Connect failures, short-lived streams, one healthy stream and a later failure.
    durations = iter([None, 0, 10, None, 10, 10, 80, 90, None])
    expected = [4, 8, 16, 32, 64, 90, 90, 4, 8]

    def socket():
        nonlocal clock_ns
        duration = next(durations)
        if duration is not None:
            start = clock_ns
            for sec in range(0, duration + 1, 10):
                clock_ns = start + sec * c.S
                rec.received(clock_ns, clock_ns, [{"kind": "heartbeat"}])
        raise ConnectionError("no_receipts")

    def sleep(delay):
        nonlocal clock_ns
        assert rec.last_gap["planned_retry_delay_s"] == delay
        waits.append(delay)
        clock_ns += delay * c.S
        rec.stop = len(waits) == len(expected)

    monkeypatch.setattr(rec, "refresh", lambda: None)
    monkeypatch.setattr(rec, "guard", lambda: None)
    monkeypatch.setattr(rec, "run_socket", socket)
    monkeypatch.setattr(c.time, "time_ns", lambda: clock_ns)
    monkeypatch.setattr(c.time, "monotonic_ns", lambda: clock_ns)
    monkeypatch.setattr(c.time, "sleep", sleep)
    rec.serve()
    assert waits == expected


def test_pending_local_control_cannot_place_orders_across_a_disconnect(
    tmp_path, monkeypatch
):
    from .engine import Engine
    from .test_engine import BASE, NS, delta, market, seeds

    rec = c.Recorder(tmp_path)
    for row in [*seeds(), delta(290, ".98", "40")]:
        ts = row.pop("recv_ns")
        rec.received(ts, ts - BASE, [row])
    # Another market's valid Gamma update arrived after the last WS receipt.
    update = market("other")
    update.pop("recv_ns")
    update["source_received_ms"] = (BASE + 302 * NS) // 10**6 - 75
    control_ns = BASE + 302 * NS
    rec.pending.append((control_ns, 302 * NS, [update]))
    detected = BASE + 306 * NS
    monkeypatch.setattr(c.time, "time_ns", lambda: detected)
    monkeypatch.setattr(c.time, "monotonic_ns", lambda: 306 * NS)
    rec.end_session("no_receipts")
    paths = sorted(rec.folder.glob("*.jsonl.zst"))
    tape = [e for f in paths for e in c.read_segment(f)]
    gap = next(e for e in tape if e["kind"] == "gap")
    assert gap["since_ns"] == gap["recv_ns"] == BASE + 290 * NS
    assert gap["monotonic_ns"] == 290 * NS and gap["detected_ns"] == detected
    assert (
        tape[-1]["recv_ns"] == control_ns
        and tape[-1]["source_received_ms"] == update["source_received_ms"]
    )
    assert [r["recv_ns"] for r in tape] == sorted(r["recv_ns"] for r in tape)
    with Engine(tmp_path / "orders.sqlite") as engine:
        for f in paths:
            engine.process_segment(f.name, c.read_segment(f))
        assert not engine.ms["m"]["orders"]
        assert engine.summary()["signals"] == 0
    assert c.gap_audit(paths)["suspect_count"] == 0
    # Last row is metadata, but restart coverage must stop at the actual frame.
    resumed = c.Recorder(tmp_path)
    assert resumed.last_sealed == control_ns and resumed.durable_wire == gap["since_ns"]


def test_control_and_proving_frame_are_atomic_across_rotation(tmp_path):
    rec = c.Recorder(tmp_path)
    rec.received(28 * c.S, 1, [dict(kind="heartbeat")])
    rec.pending.append((29 * c.S, 2, [dict(kind="subscription")]))
    rec.received(31 * c.S, 3, [])
    closed = sorted(rec.folder.glob("*.jsonl.zst"))
    assert [r["kind"] for f in closed for r in c.read_segment(f)] == [
        "connected",
        "heartbeat",
    ]
    rec.seal()
    following = sorted(rec.folder.glob("*.jsonl.zst"))[-1]
    rows = list(c.read_segment(following))
    assert [(e["kind"], e["recv_ns"]) for e in rows] == [
        ("subscription", 29 * c.S),
        ("heartbeat", 31 * c.S),
    ]
    assert rows[-1]["source"] == "ws_data_frame_no_tracked_events"


def test_legacy_tail_only_controls_flagged_without_changing_ordinals(tmp_path):
    # Legacy writer could close one file after local metadata but before the gap
    # in the next file. On restart its old since_ns was that metadata time.
    s = c.Segment(tmp_path, 10)
    s.put(10, 10, [dict(kind="market")])
    s.put(11, 11, [dict(kind="book")])
    s.put(20, 20, [dict(kind="market")])
    s.seal()
    g = c.Segment(tmp_path, 25)
    g.put(25, 25, [dict(kind="gap", reason="process_restart", since_ns=20)])
    g.put(26, 26, [dict(kind="settlement")])
    g.seal()
    paths = [s.path, g.path]
    assert c.sealed_cursors(paths) == (26, 11)
    issue = c.gap_audit(paths)["suspect_gaps"]
    assert len(issue) == 1 and issue[0]["last_wire_ns"] == 11
    assert issue[0]["local_rows"] == [
        dict(file=s.path.name, row=2, kind="market", recv_ns=20)
    ]


def test_legacy_pre_wire_controls_never_prove_coverage(tmp_path):
    s = c.Segment(tmp_path, 10)
    s.put(10, 10, [dict(kind="gap", reason="startup", since_ns=None)])
    s.put(11, 11, [dict(kind="subscription"), dict(kind="market")])
    s.seal()
    assert c.sealed_cursors([s.path]) == (11, None)
    assert c.gap_audit([s.path])["suspect_gaps"] == []


def test_clock_rollback_retains_detection_and_control_receipt_without_retiming_wire(
    tmp_path, monkeypatch
):
    rec = c.Recorder(tmp_path)
    rec.received(290, 190, [{"kind": "heartbeat"}])
    rec.pending.append((281, 191, [{"kind": "market", "source_received_ms": 17}]))
    monkeypatch.setattr(c.time, "time_ns", lambda: 282)
    monkeypatch.setattr(c.time, "monotonic_ns", lambda: 192)
    rec.end_session("receipt_clock_or_silence")
    rows = [
        r for f in sorted(rec.folder.glob("*.jsonl.zst")) for r in c.read_segment(f)
    ]
    assert (
        rows[-2]["kind"] == "gap"
        and rows[-2]["detected_ns"] == 282
        and rows[-2]["recv_ns"] == 290
    )
    assert (
        rows[-1]["kind"] == "market"
        and rows[-1]["recv_ns"] == 290
        and rows[-1]["control_observed_ns"] == 281
    )
    assert (
        rows[-1]["source_received_ms"] == 17
        and rec.guard() == "receipt_clock_or_silence"
    )
