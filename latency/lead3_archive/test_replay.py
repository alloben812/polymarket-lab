from .market_replay import run_market

META = dict(
    condition_id="a",
    slug="btc-up-or-down",
    asset="BTC",
    cluster="BTC 2026-08-18",
    end_ms=3_600_000,
    close_ms=6000,
    outcomes=["Up", "Down"],
    tokens=["101", "102"],
    winner="Down",
    min_size="5",
    actual_fee=".02",
)


def snap(t, b, a, seq=0):
    return dict(
        event_type="book",
        received_ms=t,
        sequence=seq,
        row_ordinal=seq,
        bids=[{"price": b, "size": "20"}],
        asks=[{"price": a, "size": "20"}],
    )


def bbo(t, b, a):
    return dict(
        event_type="best_bid_ask",
        received_ms=t,
        sequence=4,
        row_ordinal=4,
        best_bid=b,
        best_ask=a,
    )


def test_mirrored_favorite_fak_never_sees_post_fill_data():
    # Canonical token is Up. A bid of .04 supplies Down asks at .96.
    rows = [snap(-5, ".04", ".06"), bbo(-1, ".04", ".06"), snap(2001, ".01", ".02")]
    g = run_market(META, "101", rows, [])["grids"][0]
    [fill] = g["rows"]
    assert fill["status"] == "filled" and fill["token"] == "102" and fill["won"] is True
    assert fill["t_d"] == 0 and abs(float(fill["avg_px"]) - 0.96) < 1e-12
    assert g["bbo"] == {"matched": 1}
    assert fill["cost_usd_gamma_rate"] != fill["cost_usd"]


def test_receipt_time_gaps_and_future_resolution():
    g = run_market(META, "101", [snap(1, ".94", ".96")], [])["grids"][0]
    assert g["rows"][0] == [0, "unmeasured", 1]
    assert g["rows"][1]["t_d"] == 5000 and g["rows"][1]["status"] == "missed"
    assert g["unmeasured"] == 1


def test_wide_poll_continues_and_missed_then_outside_censors_market():
    meta = dict(META, close_ms=20000)
    rows = [
        snap(-1, ".88", ".96"),
        snap(4000, ".94", ".96"),
        snap(6700, ".94", ".98"),
        snap(12000, ".94", ".96"),
    ]
    g = run_market(meta, "101", rows, [])["grids"][0]
    assert g["counts"] == {"not_by_book": 1, "missed": 1, "not_by_price": 1}


def test_price_changes_before_witnessed_book_never_seed_depth():
    row = dict(
        event_type="price_change",
        received_ms=0,
        sequence=1,
        row_ordinal=1,
        side="BUY",
        price=".04",
        size="10",
    )
    g = run_market(META, "101", [row], [])["grids"][0]
    assert g["counts"] == {"unmeasured": 2}


def test_distinct_utc_grids_observe_distinct_books():
    out = run_market(META, "101", [snap(1, ".94", ".96")], [])["grids"]
    assert out[0]["rows"][0][1] == "unmeasured"
    assert out[1]["rows"][0]["t_d"] == 1000 and out[1]["rows"][0]["status"] == "filled"


def test_missing_hour_invalidates_pending_and_requires_new_seed():
    # A signal two seconds before the missing hour cannot be backfilled by
    # a snapshot that arrives during or after the lost interval.
    meta = dict(META, end_ms=7_194_000, close_ms=3_610_000)
    start = 3_594_000
    rows = [snap(start - 1, ".94", ".96")]
    out = run_market(meta, "101", rows, ["1970-01-01T01"])
    pending = [g for g in out["grids"] if g["counts"].get("unmeasured")]
    # Earlier grid rows did finish before 01:00; later polls lose their quote.
    assert pending or any(g["counts"].get("filled") for g in out["grids"])
    g = run_market(
        dict(meta, end_ms=7_198_000),
        "101",
        [snap(3_597_999, ".94", ".96")],
        ["1970-01-01T01"],
    )["grids"][3]
    assert g["counts"].get("filled", 0) == 0 and g["counts"]["unmeasured"] >= 1


def test_venue_time_opening_only_seeds_if_proven_causal():
    row = dict(snap(-5, ".94", ".96"), event_type="opening", safe=True)
    out = run_market(META, "101", [row], [])
    assert out["opening_evidence"] == {"causal_seed": 1}
    assert out["grids"][0]["counts"] == {"filled": 1}
    bad = run_market(META, "101", [dict(row, safe=False)], [])
    assert bad["opening_evidence"] == {"unproven": 1}
    assert bad["grids"][0]["counts"] == {"unmeasured": 2}


def test_explicit_complement_depth_has_priority_and_mirrored_delta_updates_it():
    # The published complement has only two shares at .96, though the price
    # inferred from the canonical bid has twenty. It cannot trigger the ticket.
    primary = snap(-10, ".04", ".06")
    secondary = dict(snap(-9, ".94", ".96"), complementary=True)
    secondary["asks"][0]["size"] = "2"
    rows = [
        primary,
        secondary,
        dict(
            event_type="price_change",
            received_ms=4999,
            sequence=3,
            row_ordinal=3,
            price=".04",
            size="30",
            side="BUY",
            mirror_dropped=True,
        ),
    ]
    out = run_market(dict(META, close_ms=10000), "101", rows, [])
    assert out["grids"][0]["rows"][0] == [0, "insufficient_size", 1]
    assert (
        out["grids"][0]["rows"][1]["t_d"] == 5000
        and out["grids"][0]["rows"][1]["status"] == "filled"
    )
