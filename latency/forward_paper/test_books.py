from latency.forward_paper.books import Books, TokenHistory


def snapshot(token="up", ts=200, bid=".4", ask=".6"):
    return {
        "asset_id": token,
        "event_type": "book",
        "timestamp": str(ts),
        "bids": [{"price": bid, "size": "9"}],
        "asks": [{"price": ask, "size": "22"}],
    }


def change(ts, price, size, bid=None, ask=None):
    level = {"side": "BUY", "price": price, "size": size}
    if bid is not None:
        level.update(best_bid=bid, best_ask=ask)
    return {
        "event_type": "price_change",
        "asset_id": "up",
        "timestamp": str(ts),
        "price_changes": [level],
    }


def test_frame_updates_apply_together_and_queries_do_not_borrow_later_depth():
    b = Books()
    m = {"tokens": {"Up": "up", "Down": "down"}}
    b.frame(1000, [snapshot(), snapshot("down")])
    b.frame(
        1050,
        [
            {
                "event_type": "best_bid_ask",
                "timestamp": "210",
                "asset_id": "up",
                "best_bid": ".5",
                "best_ask": ".6",
            },
            change(210, ".5", "3", ".5", ".6"),
        ],
    )
    assert b.pair(m, 999) is None
    assert b.pair(m, 1049)["up"]["bids"] == [["0.4", "9"]]
    assert b.pair(m, 1050)["up"]["bids"] == [["0.5", "3"], ["0.4", "9"]]
    assert b.pair(m, 2551) is None
    b.frame(1051, [change(211, ".5", "0", ".4", ".6")])
    assert b.pair(m, 1051)["up"]["bids"] == [["0.4", "9"]]


def test_stale_identical_preserves_levels_and_differing_snapshot_requires_fresh_anchor():
    h = TokenHistory()
    h.update(1000, [snapshot()])
    h.update(1010, [snapshot(ts=100)])
    assert h.at(1010)["asks"] == [["0.6", "22"]]
    h.update(1020, [snapshot(ts=130, ask=".3")])
    assert h.at(1019) is not None and h.at(1020) is None
    h.update(1030, [change(201, ".4", "11")])
    assert h.at(1030) is None
    h.update(1040, [snapshot(ts=202, ask=".51")])
    assert h.at(1040)["asks"] == [["0.51", "22"]]
    assert h.at(1039) is None


def test_corrupt_depth_locked_or_duplicates_and_missing_timestamp():
    h = TokenHistory()
    h.update(1010, [snapshot(bid=".6", ask=".6")])
    assert h.at(1010) is None
    h.update(1020, [snapshot(ts=203)])
    bad = snapshot(ts=205)
    bad["asks"] *= 2
    h.update(1030, [bad])
    assert h.at(1030) is None
    bad = snapshot(ts=210)
    del bad["timestamp"]
    h.update(1040, [bad])
    assert h.at(1040) is None


def test_unsubscribed_token_cannot_reuse_its_depth():
    b = Books()
    m = {"tokens": {"Up": "up", "Down": "down"}}
    b.frame(1000, [snapshot(), snapshot("down")])
    b.reset_tokens(["up"])
    b.frame(1020, [change(201, ".41", "6")])
    assert b.pair(m, 1020) is None
    b.frame(1050, [snapshot(ts=212)])
    assert b.pair(m, 1050)
    b.clear()
    assert b.pair(m, 1050) is None
