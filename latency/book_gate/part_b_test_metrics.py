from datetime import UTC, datetime
import json

import pytest

from latency.book_gate.part_b_metrics import clusters, score_market, summarize

A = b"a" * 32
B = b"b" * 32
H = int(datetime(2026, 10, 2, tzinfo=UTC).timestamp() * 1000)


def row(kind, t, token=A, **kw):
    return dict(
        event_type=kind,
        timestamp=H + t,
        row_ordinal=t,
        sequence=t,
        recv_lag_ms=0,
        asset_id=token,
        **kw,
    )


def bbo(t, bid, ask):
    return row("best_bid_ask", t, best_bid=bid, best_ask=ask)


def trade(t, p=0.56, token=A, side="BUY", size=2):
    return row("last_trade_price", t, token, price=p, side=side, size=size)


def lvl(p, q):
    return {"price": p, "size": q}


def fixture():
    opening = dict(
        best_bid="0.49",
        best_ask="0.51",
        bids=[lvl("0.49", 100)],
        asks=[lvl("0.51", 10)],
    )
    rows = [
        trade(41600),
        trade(42000, 0.44, B, "SELL", 3),
        bbo(42000, 0.51, 0.53),
        bbo(43000, 0.55, 0.57),
        bbo(50000, 0.59, 0.61),
        trade(44500, 0.49, B, "SELL", 4),
        row("price_change", 47000, price="0.51", size=4, side="SELL"),
    ]
    return opening, rows


def run(rows, op=None):
    return score_market(rows, canonical=A, start_ms=H, fee_rate=0.05, opening=op)


def test_registered_clocks_and_fees():
    op, rows = fixture()
    r = run(rows, op)
    [e] = r["repricings"]
    [tr] = r["triggers"]
    assert (e["t"], e["candidate"]) == (H + 42000, H + 43000)
    assert e["primary"]["status"] == "confirmed"
    assert e["primary"]["exits"]["5000"] == {"reduced": 6, "taken": 4, "cancelled": 2}
    assert tr["t"] == H + 42000 and tr["direction"] == 1
    fill = tr["fill"]["1000"]["20"]
    assert fill["shares"] == 10 and fill["cost"] == pytest.approx(5.1)
    assert fill["fee"] == pytest.approx(10 * 0.05 * 0.51 * 0.49)
    assert fill["pnl"] == pytest.approx(10 * (0.6 - 0.51) - fill["fee"])
    assert tr["fill"]["5000"]["20"]["shares"] == 4
    json.dumps(r, allow_nan=False)


def test_no_future_in_trigger_or_fill():
    op, rows = fixture()
    r = run(rows + [bbo(100000, 0.29, 0.31)], op)
    assert r["repricings"][0]["primary"]["status"] == "reverted"
    tr = r["triggers"][0]
    assert tr["fill"]["1000"]["20"]["shares"] == 10
    assert tr["fill"]["1000"]["20"]["pnl"] < 0


def test_equal_time_second_print_does_not_trigger():
    op, _ = fixture()
    trades = [trade(42000), trade(42000)]
    assert not run(trades, op)["triggers"]
    assert len(run(trades + [trade(42001)], op)["triggers"]) == 1


def test_snapshot_effective_on_receipt_and_missing_depth_is_unknown():
    op, rows = fixture()
    seed = dict(best_bid="0.49", best_ask="0.51")
    snapshot = row("book", 0, bids=op["bids"], asks=op["asks"])
    snapshot["recv_lag_ms"] = 46500
    r = run(rows + [snapshot], seed)
    e = r["repricings"][0]["primary"]
    assert e["standing"]["0"] is None and e["exits"]["5000"] is None
    assert r["triggers"][0]["fill"]["2000"] is None
    assert r["triggers"][0]["fill"]["5000"]["20"]["shares"] == 4


def test_no_fills_at_or_after_resolution_and_resolution_mark_used():
    op, rows = fixture()
    res = row("market_resolved", 44000, winning_asset_id=A)
    r = run(rows + [res], op)
    tr = r["triggers"][0]
    assert tr["mark"] == 1 and tr["fill"]["1000"]["20"]["shares"] == 0
    assert r["repricings"][0]["primary"]["standing"]["2000"]["shares"] == 0


def test_no_unknown_prehistory_or_one_sided_fabricated_mid():
    op, rows = fixture()
    assert not run([bbo(20000, 0.49, 0.51), *rows], None)["triggers"]
    assert not run([bbo(15000, 0, 1), bbo(20000, 0.49, 0.51), *rows], op)["repricings"]


def test_down_direction_walks_bids_and_maps_complement():
    op, rows = fixture()
    r = run(
        [
            trade(40010, 0.55, B, "BUY"),
            trade(42000, 0.45),
            bbo(43000, 0.42, 0.44),
            bbo(70000, 0.29, 0.31),
        ],
        op,
    )
    [tr] = r["triggers"]
    assert tr["direction"] == -1 and tr["price"] == 0.45
    # Cap is .56 on the complement: .51 cost qualifies, canonical bid .49.
    fill = tr["fill"]["1000"]["20"]
    assert fill["cost"] == pytest.approx(20) and fill["shares"] == pytest.approx(
        20 / 0.51
    )
    assert fill["pnl"] > 0


def test_union_and_season_denominators_include_empty_hours():
    def e(t, key, c):
        return {"t": t, "key": key, "cid": key, "category": c}

    grouped = clusters(
        [
            e(0, "a", "sports"),
            e(59900, "a", "sports"),
            e(60400, "b", "sports"),
            e(60500, "c", "crypto"),
            e(140000, "a", "sports"),
        ]
    )
    assert grouped[0]["cluster"] == grouped[2]["cluster"]
    assert len({x["cluster"] for x in grouped}) == 3
    op, rows = fixture()
    m = {**run(rows, op), "cid": "one", "family": "lol", "event_slug": "match"}
    output = summarize([m], hours_by_family={"lol": [H, H + 3600000]})["lol"]
    assert (
        output["all"]["exposure_seconds"] == 5920
        and output["season_late"]["hours"] == 0
    )
    live = output["all"]["real_time"]["1000"]["20"]
    assert live["ci95_per_week"] == pytest.approx([live["per_week"], live["per_week"]])
    assert (
        output["all"]["primary"]["upper"]["5000"]["50"][
            "largest_positive_cluster_share"
        ]
        == 1
    )
    with pytest.raises(ValueError):
        summarize([m, m], hours_by_family={"lol": [H]})
    json.dumps(output, allow_nan=False)


def test_empty_stale_depth_is_not_a_contributing_cluster():
    op, rows = fixture()
    op["asks"] = [lvl("0.95", 100)]
    rows = [r for r in rows if r["event_type"] != "price_change"]
    m = {**run(rows, op), "cid": "a", "family": "lol", "event_slug": "a"}
    result = summarize([m], hours_by_family={"lol": [H]})["lol"]["all"]["primary"][
        "upper"
    ]["5000"]["50"]
    assert result["clusters_with_depth"] == 1 and result["contributing_clusters"] == 0
