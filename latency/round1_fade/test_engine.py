from .engine import assess, book_at, moves, walk, HOUR


def prints():
    return [(-20000 + i * 1000, -20000 + i * 1000, i, 0.5) for i in range(5)] + [
        (200000, 200000, 5, 0.53),
        (205000, 204999, 6, 0.60),
        (205001, 205000, 7, 0.33),
    ]


def test_rule_is_causal_and_independent_per_delay():
    five = list(moves(prints(), 0, HOUR, 5))
    thirty = list(moves(prints(), 0, HOUR, 30))
    assert [(r["t0_ms"], r["side"], r["confirmation_ms"]) for r in five] == [
        (200000, 1, 205000)
    ]
    assert [(r["t0_ms"], r["side"]) for r in thirty] == [(200000, 0)]
    assert not list(moves(prints()[:6], 0, HOUR, 5))
    flat = [(1, 1, i, 0.5) for i in range(5)] + [(1, 1, 6, 0.61)]
    assert not list(moves(flat, 0, HOUR, 5))


def test_mirror_fees_and_exit_without_future_rows():
    market = dict(start_ms=0, cid="cid", match_id="match", rate=0.05, winner=1)

    def dr(rt, kind, **kw):
        return dict(
            rt=rt,
            ts=kw.pop("ts", rt),
            ord=kw.pop("ord", 1),
            token=kw.pop("token", 0),
            kind=kind,
            **kw,
        )

    book = dr(
        205100,
        "book",
        bids=[(0.48, 10), (0.47, 20), (0.46, 10), (0.45, 200)],
        asks=[(0.56, 10)],
    )
    bbo = dr(205101, "best_bid_ask", bb=0.48, ba=0.56)
    rs = [
        dr(
            rt,
            "last_trade_price",
            ts=ts,
            ord=o,
            px=p if o % 2 == 0 else round(1 - p, 5),
            token=o % 2,
        )
        for rt, ts, o, p in prints()
    ]
    rs.extend(
        [
            book,
            bbo,
            dr(206100, "price_change", ts=205999, side="BUY", px=0.48, size=0),
            dr(800000, "book", bids=[(0.2, 10)], asks=[(0.4, 10)]),
        ]
    )
    parts = [
        dict(hour_start=i, opening={}, rows=[r for r in rs if i <= r["rt"] < i + HOUR])
        for i in [-HOUR, 0, HOUR]
    ]
    rows = assess(market, parts, 0, collected_until=HOUR + 800000)
    x = next(r for r in rows if r["delay_s"] == 5 and r["stake_usd"] == 50)
    assert x["filled"] and x["alive"] and x["shares"] == 40 and x["bbo_match"]
    assert abs(x["cost"] - (0.52 * 10 + 0.53 * 20 + 0.54 * 10)) < 1e-9
    fee = 0.05 * (10 * 0.52 * 0.48 + 20 * 0.53 * 0.47 + 10 * 0.54 * 0.46)
    assert abs(x["v_hold"] - (40 - x["cost"] - fee)) < 1e-9
    assert (
        abs(x["v_exit10"] - (10 * 0.6 - 10 * 0.05 * 0.6 * 0.4 + 30 - x["cost"] - fee))
        < 1e-9
    )


def test_venue_order_filters_late_receipt_before_applying_changes():
    rs = [
        dict(kind="book", ts=90, rt=99, ord=90, bids=[(0.40, 2)], asks=[(0.55, 4)]),
        dict(kind="price_change", ts=95, rt=101, ord=1, side="BUY", px=0.41, size=10),
        dict(kind="price_change", ts=80, rt=100, ord=2, side="BUY", px=0.45, size=10),
    ]
    assert book_at(rs, None, 100)[0][0] == {0.40: 2}
    assert book_at(rs, None, 101)[0][0] == {0.40: 2, 0.41: 10}


def test_book_not_available_and_no_extrapolated_fill():
    assert book_at([], None, 100) == (None, None)
    assert walk([(0.4, 5), (0.5, 10)], budget=50, limit=0.42)[:2] == (5, 2)


def test_tick_extremes_tie_is_earliest_direction():
    tape = [(-1000 + i, -1000 + i, i, 0.2) for i in range(5)] + [
        (0, 0, 8, 0.3),
        (1000, 1000, 9, 0.1),
    ]
    assert list(moves(tape, 0, 60_000, 5))[0]["side"] == 1


def test_stored_source_uses_visible_partition_changes_before_touching_prices():
    from .engine import book_activity, select_stored

    def row(i, k, t):
        return dict(token=i, kind=k, rt=t)

    p = dict(
        opening={},
        rows=[
            row(0, "book", 1),
            row(1, "book", 1),
            row(1, "price_change", 20),
            row(0, "price_change", 40),
            row(0, "price_change", 50),
        ],
    )
    act = book_activity(p)
    assert select_stored(p, act, 10) == (None, "ambiguous_book_source")
    assert select_stored(p, act, 20) == (1, "most_received_price_changes")
    assert select_stored(p, act, 40) == (None, "ambiguous_book_source")
    assert select_stored(p, act, 50) == (0, "most_received_price_changes")
    p["opening"] = {0: {"depth_asof": 4, "at": 5}}
    assert select_stored(p, act, 10) == (0, "unique_native_opening_depth")
    assert select_stored(p, act, 20) == (None, "opening_activity_conflict")
    assert select_stored(p, act, 40) == (None, "ambiguous_book_source")
    assert select_stored(p, act, 50) == (0, "most_received_price_changes")


def test_empty_observed_book_and_no_source_are_distinct():
    from .engine import book_activity, select_stored

    p = dict(opening={}, rows=[])
    assert select_stored(p, book_activity(p), 50) == (None, "missing_book")
    p["rows"].append(dict(token=1, kind="book", rt=50, ts=50, ord=1, bids=[], asks=[]))
    assert select_stored(p, book_activity(p), 50) == (1, "unique_native_snapshot")
    assert book_at(p["rows"], None, 50) == (({}, {}), None)
