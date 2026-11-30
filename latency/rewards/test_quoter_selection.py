from datetime import UTC, datetime
import json

import pytest
import zstandard

from . import quoter_selection as q

TICK = 29934529
ASOF = (TICK + 1) * 60000
END = datetime.fromtimestamp((ASOF + q.DAY_MS + 1000) / 1000, UTC).isoformat()


def book(cid, token, bid=0.21, ask=0.80, tick=0.01, size=250):
    return dict(
        market=cid,
        asset_id=token,
        tick_size=tick,
        bids=[[str(bid), str(size)]],
        asks=[[str(ask), str(size)]],
    )


def fixture(cid="a", rate=50, size=20, band=4.5, end=END, active=True):
    config = dict(
        condition_id=cid,
        total_daily_rate=rate,
        rewards_min_size=size,
        rewards_max_spread=band,
        rewards_config=[],
    )
    meta = dict(
        conditionId=cid,
        slug="s" + cid,
        tokens=["yes" + cid, "no" + cid],
        outcomes=["Yes", "No"],
        active=active,
        closed=False,
        enableOrderBook=True,
        acceptingOrders=True,
        endDate=end,
    )
    return config, meta, [book(cid, "yes" + cid), book(cid, "no" + cid, 0.20, 0.79)]


def data(*fixtures, tick=TICK):
    base = tick * 60000
    return [
        dict(type="start", minute=tick, start_ms=base),
        dict(type="current", received_ms=base + 1000, configs=[f[0] for f in fixtures]),
        dict(type="books", received_ms=base + 20000, books=[f[2][0] for f in fixtures]),
        dict(type="books", received_ms=base + 25000, books=[f[2][1] for f in fixtures]),
        dict(type="gamma", received_ms=base + 40000, markets=[f[1] for f in fixtures]),
        dict(
            type="end",
            minute=tick,
            finished_ms=base + 55000,
            universe_closed=True,
            multi_closed=True,
            books_complete=True,
        ),
    ]


def save(tmp_path, rows):
    p = tmp_path / "minute.jsonl.zst"
    # The on-disk recorder writes compact JSON so its optional book-skip filter applies.
    p.write_bytes(
        zstandard.ZstdCompressor().compress(
            (
                "\n".join(json.dumps(x, separators=(",", ":")) for x in rows) + "\n"
            ).encode()
        )
    )
    return p


def test_rounded_half_band_actual_pair_capital_and_public_exposure(tmp_path):
    low = fixture("low", rate=7)
    x = data(fixture(), low)
    x[4]["markets"][0].update(tokens=["noa", "yesa"], outcomes=["No", "Yes"])
    s = q.read_snapshot(save(tmp_path, x), TICK, ASOF, watch=["a"])
    m = s["markets"]["a"]
    assert (
        s["completed_ms"] < ASOF
        and m["book_first_ms"] == TICK * 60000 + 20000
        and m["book_ms"] == TICK * 60000 + 25000
    )
    assert (
        m["book_valid"]
        and m["mid"] == pytest.approx(0.505)
        and m["tokens"] == ["yesa", "noa"]
    )
    assert (m["yes_bid"], m["no_bid"]) == pytest.approx((0.48, 0.47))
    assert m["collateral"] == 19 and m["size"] == 20 and m["eligible"]
    assert (
        m["competitor"] == 0
        and m["own"] > 0
        and m["share"] == 1
        and m["rank_score"] == pytest.approx(50 / 19)
    )
    assert m["yes_book"]["asset_id"] == "yesa" and "yes_book" not in s["markets"]["low"]
    assert (
        s["breadth"]["scored"] == 2
        and s["breadth"]["zero_pool_usd_day"] == 57
        and s["breadth"]["eligible"] == 1
    )
    assert s["markets"]["low"]["reason"] == "rate_below_50"


def test_score_single_side_in_and_out_of_central_zone_and_unknown_depth():
    y = book("a", "A", 0.48, 0.52)
    both = q.score_resting(y, 20, 4, 0.49, 0.49)
    assert both["share"] == pytest.approx(11.25 / (11.25 + 62.5))
    one = q.score_resting(y, 20, 4, 0.49, None, no_live=False)
    # Mid is (.49+.52)/2 while just the YES bid is live.
    assert one["adjusted_mid"] == 0.505
    assert one["own"] == pytest.approx(20 * (1 - 0.015 / 0.04) ** 2 / 3)
    assert one["yes_inside"] and not one["no_inside"]
    tail = q.score_resting(book("a", "A", 0.03, 0.07), 20, 4, 0.04, None, no_live=False)
    assert tail["yes_inside"] and tail["own"] == 0 and tail["share"] == 0
    assert (
        q.score_resting(
            book("a", "A", 0.04, 0.94, size=1), 20, 4, 0.04, None, no_live=False
        )["share"]
        is None
    )


def test_gates_previous_closed_slot_exact_boundaries_and_unknowns(tmp_path):
    stop = datetime.fromtimestamp((ASOF + q.DAY_MS) / 1000, UTC).isoformat()
    aa = fixture("exact", size=62.5, band=20)
    # Mid is .5, half-band bids 0.4 + 0.4, actual collateral at 62.5 shares is exactly $50.
    for f in (aa,):
        f[2][0].update(bids=[[".20", "250"]])
        f[2][1].update(asks=[[".80", "250"]])
    bb = fixture("over", size=62.51, band=20)
    bb[2][0].update(bids=[[".20", "250"]])
    bb[2][1].update(asks=[[".80", "250"]])
    cc = fixture("unknown")
    del cc[1]["active"]
    del cc[1]["closed"]
    dd = fixture("closed")
    dd[1]["closed"] = True
    x = data(aa, bb, cc, dd, fixture("soon", end=stop), fixture("noend", end=None))
    source = save(tmp_path, x)
    assert q.read_snapshot(source, TICK, ASOF)["markets"]["exact"]["eligible"]
    s = q.read_snapshot(source, TICK, ASOF)
    assert (
        s["markets"]["exact"]["collateral"] == 50
        and not s["markets"]["over"]["eligible"]
    )
    assert [s["markets"][k]["closed"] for k in ("unknown", "closed", "exact")] == [
        None,
        True,
        False,
    ]
    assert [
        s["markets"][k]["eligible"] for k in ("unknown", "closed", "noend", "soon")
    ] == [False] * 4
    with pytest.raises(ValueError, match="late|available"):
        q.read_snapshot(source, TICK, TICK * 60000 + 30000)
    with pytest.raises(ValueError, match="unsealed"):
        q.read_snapshot(save(tmp_path, x[:-1]), TICK, ASOF)


def test_invalid_one_pair_and_lower_rate_markets_do_not_drop_coverage(tmp_path):
    x = data(fixture("a"), fixture("b"), fixture("c", rate=2))
    x[3]["books"][1]["asks"] = [["0.75", "80"]]
    x[3]["books"].pop()
    x[-1]["books_complete"] = False
    s = q.read_snapshot(save(tmp_path, x), TICK, ASOF)
    assert s["list_complete"] and not s["books_complete"]
    assert s["markets"]["a"]["eligible"]
    assert (
        s["markets"]["b"]["reason"] == "mirror_mismatch"
        and s["markets"]["b"]["mid"] is None
    )
    assert s["breadth"]["listed"] == 3 and s["breadth"]["unknown"] == 2
    assert s["markets"]["c"]["reason"] == "missing_pair"


def test_causal_cutoff_on_new_utc_day_and_source_identity(tmp_path):
    last = 1440 * 20000 - 1
    cutoff = (last + 1) * 60000
    a = fixture("a")
    b = fixture("b")
    a[0]["rewards_config"] = [
        dict(start_date="2024-01-01", end_date="2029-01-01", rate_per_day=76)
    ]
    x = data(a, b, tick=last)
    s = q.read_snapshot(save(tmp_path, x), last, cutoff)
    assert (
        s["previous_utc_day"]
        and set(s["markets"]) == {"a"}
        and s["markets"]["a"]["rate"] == 76
    )
    x = data(a, b)
    extra = dict(
        type="multi",
        received_ms=TICK * 60000 + 500,
        markets=[
            dict(
                condition_id="a",
                end_date=END,
                rewards_config=[
                    dict(start_date="2024", end_date="2029", rate_per_day=60)
                ],
                rewards_min_size=20,
                rewards_max_spread=4.5,
                tokens=[
                    dict(token_id="yesa", outcome="No"),
                    dict(token_id="noa", outcome="Yes"),
                ],
            )
        ],
    )
    x.insert(2, extra)
    s = q.read_snapshot(save(tmp_path, x), TICK, ASOF)
    assert (
        s["markets"]["a"]["reason"] == "source_conflict"
        and s["markets"]["b"]["eligible"]
    )


def test_portfolio_greedy_exact_cash_ties_and_ten_places():
    snap = {
        "markets": {
            str(i): dict(cid=str(i), eligible=True, rank_score=1, collateral=20)
            for i in range(12)
        }
    }
    chosen = q.select_portfolio(snap, 999, 20, excluded=["0"])
    assert len(chosen) == 10 and sum(m["collateral"] for m in chosen) == 200
    assert [m["cid"] for m in chosen] == sorted(set(snap["markets"]) - {"0"})[:10]
    mid = snap["markets"]["1"]
    mid.update(rank_score=100, collateral=45)
    snap["markets"]["2"].update(rank_score=99, collateral=50)
    chosen = q.select_portfolio(snap, 65)
    assert [x["cid"] for x in chosen] == ["1", "0"]


def test_resting_quantity_is_fixed_when_reward_minimum_changes():
    y = book("a", "A", 0.48, 0.52)
    original = q.score_resting(y, 20, 4, 0.49, 0.49)
    smaller_minimum = q.score_resting(y, 10, 4, 0.49, 0.49, quoted_size=20)
    assert smaller_minimum["own"] == original["own"]
    larger_minimum = q.score_resting(y, 25, 4, 0.49, 0.49, quoted_size=20)
    assert larger_minimum["own"] == 0 and larger_minimum["share"] == 0
    assert larger_minimum["competitor"] == pytest.approx(original["competitor"])
    # When an under-minimum order joins existing size at the same price, the
    # combined level still changes the midpoint but the small order earns zero.
    y["bids"].append([".49", "8"])
    z = q.score_resting(y, 25, 4, 0.49, None, no_live=False, quoted_size=20)
    assert z["adjusted_mid"] == 0.505 and z["own"] == 0
