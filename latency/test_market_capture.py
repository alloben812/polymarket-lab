"""Public market recorder contracts, with deterministic receipt clocks and no network."""

from collections import deque
import json
from queue import SimpleQueue

import pytest

from latency import market_capture as mc


def book(bid="0.2", ask="0.25"):
    return {
        "event_type": "book",
        "asset_id": "7",
        "bids": [{"price": bid, "size": "4"}] if bid else [],
        "asks": [{"price": ask, "size": "8"}] if ask else [],
    }


def trade(price="0.25", side="BUY", size="2", ts="1000"):
    event = {"event_type": "last_trade_price", "asset_id": "7", "price": price}
    for key, value in (("side", side), ("size", size), ("timestamp", ts)):
        if value is not None:
            event[key] = value
    return event


def feed(tape, pairs):
    for ms, row in pairs:
        tape.accept(row, ms, ms * 1_000_000)


def test_checked_old_ask_and_quote_disappearance():
    t = mc.TokenTape(1000)
    feed(
        t,
        [
            (900, book()),
            (999, book(ask="0.26")),
            (1000, trade("0.26", ts="999")),
            (1002, trade("0.26", ts=None)),
            (1003, trade("0.26", side="SELL")),
            (1004, trade("0.26", size="0")),
            (1005, trade("0.25")),
            (1006, book(ask=None)),
            (1011, trade("0.26")),
            (1012, trade("0.26")),
        ],
    )
    t.interrupt(1100)
    row = t.summarize(900, 1100)
    assert row["baseline"]["ask"]["price"] == "0.26"
    assert row["first_trade"]["relative_ms"] == 0
    assert row["first_old_ask_trade"]["relative_ms"] == 11
    assert row["first_old_ask_trade"]["possible_first_relative_ms"] == [2, 11]
    assert row["first_old_ask_trade"]["coverage"] == "earlier_unclassified_trade"
    assert row["first_protocol_trade"]["effective_yes_price"] == "0.25"
    assert row["first_moved_ask"]["received_ms"] == 1006
    assert row["first_moved_ask"]["price"] is None
    assert row["first_moved_ask"]["from_price"] == "0.26"
    assert row["coverage_gaps_ms"] == []


@pytest.mark.parametrize(
    "outcome,side,equal,inside,effective",
    [("Yes", "BUY", "0.95", "0.94", "0.94"), ("No", "SELL", "0.05", "0.06", "0.94")],
)
def test_protocol_strict_threshold_and_side(outcome, side, equal, inside, effective):
    t = mc.TokenTape(1000, outcome)
    wrong = "BUY" if side == "SELL" else "SELL"
    feed(
        t,
        [
            (900, book()),
            (1000, trade(equal, side)),
            (1001, trade(inside, wrong)),
            (1002, trade(inside, side, ts="999")),
            (1003, trade(inside, side, size="0")),
            (1004, trade(inside, side, ts=None)),
            (1005, trade(inside, side)),
        ],
    )
    t.interrupt(1100)
    row = t.summarize(900, 1100)
    assert row["first_protocol_trade"]["relative_ms"] == 5
    assert row["first_protocol_trade"]["effective_yes_price"] == effective
    assert row["first_unclassified_protocol_trade"]["relative_ms"] == 4
    assert row["first_protocol_trade"]["possible_first_relative_ms"] == [4, 5]


def test_gap_spanning_release_cannot_establish_old_ask_or_first_move():
    t = mc.TokenTape(1000)
    feed(t, [(900, book())])
    t.interrupt(980)
    feed(t, [(1020, book(ask="0.29")), (1030, trade())])
    t.interrupt(1090)
    row = t.summarize(880, 1100)
    assert row["coverage_gaps_ms"] == [[880, 900], [980, 1020], [1090, 1100]]
    assert row["baseline"] == {}
    assert row["old_ask_trade_status"] == "no_pre_release_quote"
    assert row["first_old_ask_trade"] is None
    assert row["first_moved_ask"] is None
    assert row["first_protocol_trade"]["possible_first_relative_ms"] == [0, 30]


def test_post_release_gap_produces_interval_not_first_timestamp():
    t = mc.TokenTape(1000)
    feed(t, [(900, book())])
    t.interrupt(1005)
    feed(t, [(1015, trade()), (1020, book(ask="0.3"))])
    t.interrupt(1100)
    row = t.summarize(900, 1100)
    assert row["first_old_ask_trade"]["possible_first_relative_ms"] == [5, 15]
    assert row["first_moved_ask"]["possible_first_relative_ms"] == [5, 20]
    assert row["first_moved_ask"]["coverage"] == "gap_before_or_at_receipt"


def test_missing_size_preserves_uncertainty_and_unknown_payload_is_never_recorded():
    t = mc.TokenTape(1000)
    raw = [dict(trade(size=None), transaction_hash="private", account="secret")]
    clean = list(mc.safe_events(raw, {"7": {"condition_id": "0xa"}}))
    assert clean == [trade(size=None)]
    feed(t, [(900, book()), (1001, clean[0])])
    t.interrupt(1100)
    row = t.summarize(900, 1100)
    assert row["old_ask_trade_status"] == "incomplete_coverage"
    assert row["protocol_trade_status"] == "incomplete_coverage"
    assert row["first_protocol_trade"] is None


def test_selected_mapped_slugs_and_conflicting_published_identity():
    mapping = json.loads((mc.MAPPINGS / "jolts.json").read_text())
    event = mapping["events"][0]
    seen = []

    def outage(slug):
        seen.append(slug)
        raise OSError("deliberately contains a private string")

    config = {
        "mapping": "jolts",
        "at": mapping["release_at_utc"],
        "event_slugs": [event["slug"]],
    }
    tokens, audit = mc.load_targets(config, getter=outage)
    assert len(tokens) == 16 and seen == [event["slug"]]
    assert audit["errors"][0]["reason"] == "Gamma_OSError"
    assert all(
        row["event_slug"] == event["slug"]
        and row["open_status_source"] == "stored_mapping"
        for row in tokens.values()
    )
    tokens, audit = mc.load_targets(
        config, getter=lambda slug: {"slug": slug, "id": "wrong", "markets": []}
    )
    assert (
        not tokens and audit["errors"][0]["reason"] == "Gamma_event_identity_mismatch"
    )
    with pytest.raises(ValueError, match="slug missing"):
        mc.load_targets({**config, "event_slugs": ["unexpected-slug"]}, getter=outage)


class Clock:
    def __init__(self):
        self.ms = 9900

    def time_ns(self):
        return self.ms * 1_000_000

    def monotonic_ns(self):
        return self.time_ns()

    def monotonic(self):
        return self.ms / 1000

    def sleep(self, seconds):
        self.ms += max(1, round(seconds * 1000))


@pytest.mark.parametrize("start_lateness", [0, 2505])
def test_full_public_subscription_and_tape(monkeypatch, tmp_path, start_lateness):
    clock = Clock()
    subscription = []
    packets = deque([(9901, book()), (10000, trade(ts="10000")), (10101, "PONG")])

    class Wire:
        def __enter__(self):
            self.receipts = SimpleQueue()
            return self

        def __exit__(self, *args):
            return False

        def send(self, frame):
            subscription.append(json.loads(frame))

        def recv(self, timeout, decode):
            clock.ms, row = packets.popleft()
            self.receipts.put((clock.time_ns(), clock.monotonic_ns()))
            return b"PONG" if row == "PONG" else json.dumps(row).encode()

    metadata = {
        "7": {
            "outcome": "Yes",
            "condition_id": "0xa",
            "market_id": "23",
            "event_slug": "pinned",
        }
    }
    audit = {"errors": [], "unmapped_open_market_ids": [], "closed_market_ids": []}
    monkeypatch.setattr(mc, "time", clock)
    monkeypatch.setattr(mc, "connect", lambda url, **kwargs: Wire())
    monkeypatch.setattr(mc, "load_targets", lambda event: (metadata, audit))
    start = 9900 - start_lateness
    result = mc._capture({"at": "1970-01-01T00:00:10Z"}, tmp_path, start, 10000, 10100)
    assert subscription == [
        {"type": "market", "assets_ids": ["7"], "custom_feature_enabled": True}
    ]
    assert result["tokens"]["7"]["first_old_ask_trade"]["latency_ms"] == 0
    assert result["gaps"] == [[start, 9901]]
    assert result["startup_late_ms"] == start_lateness
    assert result["subscriptions"] == [
        {
            "connection": 1,
            "planned_ms": start,
            "sent_ms": 9900,
            "completed_ms": 9900,
            "late_ms": start_lateness,
        }
    ]
    assert result["connections"] == 1 and not result["interruptions"]
    assert json.loads((tmp_path / "summary.json").read_text()) == result
    raw = [
        json.loads(line)
        for line in (tmp_path / "market.jsonl").read_text().splitlines()
    ]
    assert [row["received_ms"] for row in raw] == [9900, 9901, 10000]
    assert json.loads((tmp_path / "manifest.json").read_text())["tokens"] == metadata
    assert (tmp_path / "market.jsonl").stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        mc._capture({"at": "1970-01-01T00:00:10Z"}, tmp_path, 9900, 10000, 10100)


def test_expired_window_never_attempts_network(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        pytest.fail("no network after the release window")

    monkeypatch.setattr(mc, "load_targets", forbidden)
    monkeypatch.setattr(mc, "connect", forbidden)
    result = mc.capture({"at": "1970-01-01T00:00:00Z"}, tmp_path)
    assert result["startup_late_ms"] is None
    assert result["subscriptions"] == []
    assert result["status"] == "window_missed"
    assert result["gaps"] == [[-120_000, 300_000]]


@pytest.mark.parametrize(
    "outcome,side,raw_price",
    [("Yes", "BUY", "0.7"), ("No", "SELL", "0.3")],
)
def test_volume_excludes_the_upper_boundary_and_preserves_exchange_window_for_late_receipts(
    outcome, side, raw_price
):
    t = mc.TokenTape(1000, outcome)
    other_side = "BUY" if side == "SELL" else "SELL"
    feed(
        t,
        [
            (800, book()),
            (999, trade(raw_price, side, ts="1001")),
            (1000, trade(raw_price, side, ts="999")),
            (1001, trade(raw_price, other_side, ts="1001")),
            (1002, trade(raw_price, side, size="0", ts="1001")),
            (1003, trade(raw_price, side, size="2", ts="1000")),
            (11006, trade(raw_price, side, size="3", ts="10999")),
            (11010, trade(raw_price, side, size="9", ts="11000")),
            (11011, trade(raw_price, side, size=None, ts="11000")),
        ],
    )
    t.interrupt(12000)
    assert t.summarize(800, 12000)["protocol_volume_10s"] == {
        "messages": 2,
        "raw_shares": "5",
        "raw_effective_yes_usd": "3.5",
        "repeat_signatures": 0,
        "unclassified_messages": 0,
        "coverage": "continuous",
        "unique_fills_verified": False,
    }


def test_volume_marks_ambiguous_fills_across_reconnect_and_unclassified_reports():
    t = mc.TokenTape(1000)
    fill = trade("0.3", "BUY", "2", ts="1000")
    feed(t, [(900, book()), (1001, fill)])
    t.interrupt(1001)
    feed(
        t,
        [
            (1007, book()),
            (1010, fill),
            (1011, trade(ts=None)),
            (1012, trade(size=None)),
        ],
    )
    t.interrupt(12000)
    volume = t.summarize(900, 12000)["protocol_volume_10s"]
    assert volume["messages"] == 2
    assert volume["repeat_signatures"] == 1
    assert volume["raw_shares"] == "4" and volume["raw_effective_yes_usd"] == "1.2"
    assert volume["unclassified_messages"] == 2
    assert volume["coverage"] == "incomplete" and not volume["unique_fills_verified"]


def test_short_capture_never_claims_continuous_ten_second_coverage():
    t = mc.TokenTape(1000)
    feed(t, [(900, book()), (1050, trade("0.95")), (1060, trade("0.99", size=None))])
    t.interrupt(1100)
    row = t.summarize(900, 1100)["protocol_volume_10s"]
    assert (
        row["coverage"] == "incomplete"
        and row["messages"] == row["unclassified_messages"] == 0
    )
