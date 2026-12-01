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
