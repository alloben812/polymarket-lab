"""Synthetic, offline boundary cases for the frozen forward-tests 1.3 paper verdict."""
from __future__ import annotations

import json
from copy import deepcopy
from decimal import Decimal as D

import pytest

from tools.forward_verdict.paper import DAY_MS as DAY, book_violations, evaluate

START = 1_798_761_600_000  # 2027-01-01 UTC midnight


def ticket(lead, i, *, td=None, price=None):
    if td is None:
        td = START + (i + 1) * 10_000
    market = f"m{i}"
    if price is None:
        price = {1: ".965", 2: ".7", 3: ".96"}[lead]
    rate = D(".05" if lead == 1 else ".01")
    fee = 10 * D(price) * (1 - D(price)) * rate
    row = {"type": "decision", "lead": lead, "stage": "paper", "t_d": td, "id": str(i),
           "market": market, "token": "A", "status": "filled", "shares": "10",
           "limit": {1: ".98", 2: ".95", 3: ".96"}[lead], "delta_s": 1 if lead == 1 else 2,
           "fee_usd": str(fee), "avg_px": price, "cost_usd": str(10 * D(price) + fee),
           "cluster": market if lead == 1 else (f"event{i % 105}" if lead == 2 else f"asset{i % 125} 2027-01-01")}
    if lead == 3:
        row.update(books={"A": {"bids": [[".91", "20"], [".93", "20"]],
                                "asks": [[".97", "500"], [".96", "20"]]},
                          "B": {"bids": [[".02", "15"]], "asks": [[".06", "12"]]}},
                   ask_at_trigger=".96", bid_at_trigger=".93", ask_size_usd_at_trigger="19.2")
    return row


def outcome(row, *, won=True, when=None):
    return {"type": "outcome", "market": row["market"], "winner_token": "A" if won else "B",
            "resolved_ms": row["t_d"] + 3000 if when is None else when}


def dataset(lead, n, **kwargs):
    fills = [ticket(lead, i, **kwargs) for i in range(n)]
    return fills, [outcome(r) for r in fills]


def run(lead, rows, day, **kwargs):
    return evaluate(lead, rows, START + day * DAY, START, **kwargs)


@pytest.mark.parametrize("lead,n,days", [(1, 150, 28), (2, 420, 42), (3, 270, 42)])
def test_no_early_pass_and_complete_utc_days(lead, n, days):
    fills, results = dataset(lead, n)
    rows = fills + results
    before = evaluate(lead, rows, START + days * DAY - 1, START)
    assert before["verdict"] == "идёт" and before["calendar_days"] == days - 1
    passed = run(lead, rows, days)
    assert passed["verdict"] == "да"
    assert passed["sample_cutoff_ms"] == passed["verdict_at_ms"] == START + days * DAY
    assert passed["stats"]["filled_in_sample"] == n
    assert passed["criteria"]["mean_usd"]["result"] == "PASS"
    assert json.loads(json.dumps(passed, allow_nan=False)) == passed


def test_freezes_volume_without_settling_later_winners_instead():
    fills, results = dataset(1, 150)
    late = START + 35 * DAY
    results[0]["known_at_ms"] = late
    extras = [ticket(1, n, td=START + 29 * DAY + n) for n in range(150, 153)]
    rows = fills + results + extras + [outcome(r, won=False) for r in extras]
    waiting = run(1, rows, 33)
    assert waiting["verdict"] == "идёт"
    assert waiting["sample_fills"] == 150 and waiting["stats"]["filled_in_sample"] == 0
    assert waiting["unresolved_ids"] == ["0"]
    assert waiting["last_included_outcome_known_at_ms"] is None
    final = run(1, rows, 40)
    assert final["verdict"] == "да" and final["stats"]["losses"] == 0
    assert final["verdict_at_ms"] == final["last_included_outcome_known_at_ms"] == late
    assert run(1, rows, 40, continued=True)["verdict"] == "нет"


def test_exact_mean_boundary_deducts_logged_fee():
    fills, results = dataset(1, 150, price=".9785")   # 10 - 9.785 - .01 = .205
    for row in fills:
        row.update(fee_usd=".01", cost_usd="9.795")
    assert run(1, fills + results, 28)["verdict"] == "да"
    fills[-1]["fee_usd"] = ".010000001"
    fills[-1]["cost_usd"] = "9.795000001"
    bad = run(1, fills + results, 28)
    assert bad["criteria"]["mean_usd"]["result"] == "FAIL" and bad["verdict"] == "нет"


@pytest.mark.parametrize("lead,loss_count", [(1, 3), (3, 4)])
def test_loss_stop_on_known_prefix_exact_time(lead, loss_count):
    fills, results = dataset(lead, loss_count + 1)
    for row in results[:loss_count]:
        row["winner_token"] = "B"
    results[0]["known_at_ms"] = START + DAY
    assert run(lead, fills + results, 0)["verdict"] == "идёт"
    early = evaluate(lead, fills + results, START + DAY - 1, START)
    assert early["verdict"] == "идёт" and early["settled_prefix_count"] == 0
    final = run(lead, fills + results, 2)
    assert final["verdict"] == "нет"
    assert final["stops"][0]["at_ms"] == START + DAY
    assert final["stats"]["losses"] == loss_count and final["settled_prefix_count"] == loss_count


def test_liquidity_check_uses_the_first_30day_half_open_window_once():
    fills, results = dataset(1, 29)
    on_boundary = ticket(1, 29, td=START + 30 * DAY)
    rows = fills + results + [on_boundary, outcome(on_boundary)]
    assert run(1, rows, 29)["verdict"] == "идёт"
    rare = run(1, rows, 31)
    assert rare["verdict"] == "слишком редко" and rare["verdict_at_ms"] == START + 30 * DAY
    assert rare["checkpoints"][0]["value"] == 29
    on_boundary["t_d"] -= 1001
    assert run(1, rows, 31)["verdict"] == "идёт"


def test_210_is_checked_once_and_waits_for_that_exact_prefix():
    fills, results = dataset(2, 213)
    # 210 * (10 * .50 + .01) cost, exactly offset the first 105 wins at net +5:
    # use exact cost 5 with the .01 entry fee included.
    for row in fills[:210]:
        row.update(avg_px=".499", fee_usd=".01", cost_usd="5")
    for row in results[105:210]:
        row["winner_token"] = "B"
    results[7]["known_at_ms"] = START + 9 * DAY
    waiting = run(2, fills + results, 8)
    assert waiting["settled_prefix_count"] == 7
    assert waiting["checkpoints"] == [] and waiting["verdict"] == "идёт"
    final = run(2, fills + results, 80)
    assert final["verdict"] == "нет" and final["verdict_at_ms"] == START + 9 * DAY
    assert final["stats"]["filled_in_sample"] == 210
    assert [(cp["name"], cp["value"], cp["result"]) for cp in final["checkpoints"]] == [
        ("mean_first_210", 0, "FAIL")]


def test_lead_two_pass_measures_event_clustered_lower_bound():
    fills, results = dataset(2, 420, price=".95")
    # One losing ticket per event confounded into one large event. Weighted mean positive.
    for i in range(4):
        fills[i]["cluster"] = "bad-event"
        results[i]["winner_token"] = "B"
    report = run(2, fills + results, 42)
    assert report["stats"]["clusters"] == 106
    from pmlab.stats import ratio_cluster
    counts = [4] + [3] * 4 + [4] * 101
    amounts = [-9.50475 * 4] + [.49525 * x for x in counts[1:]]
    mean, se, _ = ratio_cluster(amounts, counts)
    assert report["stats"]["lower90"] == pytest.approx(mean - 1.2816 * se)
    assert report["stats"]["se"] == pytest.approx(se)


def test_cluster_and_loss_limits_hold_when_the_cohort_grows_past_n():
    fills, results = dataset(3, 277)
    for i, r in enumerate(fills):
        r["cluster"] = f"asset{min(i, 118) if i < 276 else 119} 2027-01-01"
    for r in results[:4]:
        r["winner_token"] = "B"
    assert run(3, fills[:-1] + results, 42)["verdict"] == "нет"   # fourth loss, regardless of volume
    results[3]["winner_token"] = "A"
    assert run(3, fills[:-1] + results, 42)["verdict"] == "идёт"
    full = run(3, fills + results, 42)
    assert full["sample_fills"] == 277 and full["stats"]["clusters"] == 120
    assert full["criteria"]["losses"]["threshold"] == 3 and full["verdict"] == "да"


def test_season_continues_same_sample_skips_pause_and_never_resets_210():
    fills, results = dataset(2, 149)
    suspended = ticket(2, 149, td=START + 65 * DAY)
    rows = fills + results + [suspended, outcome(suspended, won=False)]
    pause = run(2, rows, 68)
    assert pause["verdict"] == "пауза" and pause["verdict_at_ms"] == START + 60 * DAY
    assert pause["stats"]["filled_in_sample"] == 149 and pause["ignored_during_seasonal_pause"] == 1
    resume = {"type": "season_resume", "lead": 2, "ts_ms": START + 70 * DAY}
    new = [ticket(2, i, td=resume["ts_ms"] + i) for i in range(150, 421)]
    end = run(2, rows + [resume] + new + [outcome(r) for r in new], 100)
    assert end["verdict"] == "да" and end["stats"]["filled_in_sample"] == 420
    assert [r["name"] for r in end["checkpoints"]] == [
        "first_60_days_fills", "seasonal_pause", "seasonal_continuation", "mean_first_210"]
    assert end["stats"]["losses"] == 0
    assert run(2, dataset(2, 150)[0], 80)["verdict"] == "идёт"


@pytest.mark.parametrize("ask,bid,shares,why", [
    (".95", ".92", "20", None), (".9799", ".9499", "20", None),
    (".98", ".95", "20", "outside"), (".94999", ".92", "20", "outside"),
    (".96", ".929999", "20", "minus 0.03"), (".96", ".93", "10", "less than 10"),
    (".96", ".93", "10.41666666666", "less than 10"),
])
def test_lead_three_ladder_boundaries(ask, bid, shares, why):
    r = ticket(3, 0)
    r["books"]["A"] = {"bids": [[bid, "2"]], "asks": [[ask, shares]]}
    r.update(ask_at_trigger=ask, bid_at_trigger=bid, ask_size_usd_at_trigger=str(D(ask) * D(shares)))
    reasons = book_violations(r)
    assert (not reasons) if why is None else any(why in reason for reason in reasons)


@pytest.mark.parametrize("field", ["ask_at_trigger", "bid_at_trigger", "ask_size_usd_at_trigger"])
def test_lead_three_checks_recorded_trigger_fields_against_both_books(field):
    r = ticket(3, 0)
    r[field] = "0"
    assert any(field in msg for msg in book_violations(r))


def test_book_requires_both_midpoints_unique_favourite_and_trigger_time_evidence():
    r = ticket(3, 0)
    r["books"]["B"] = deepcopy(r["books"]["A"])
    assert "higher midpoint" in " ".join(book_violations(r))
    r["books"]["B"]["asks"] = [[".982", "20"]]
    assert "higher midpoint" in " ".join(book_violations(r))
    r["books"]["B"]["bids"] = []
    assert book_violations(r)
    del r["books"]["B"]
    assert book_violations(r)


def test_invalid_fill_excluded_keeps_pass_impossible_and_reports_wide_markets():
    fills, results = dataset(3, 271)
    fills[0]["books"]["A"]["bids"] = []
    wide = {**ticket(3, 1000), "status": "not_by_book", "id": "wide"}
    same_market_then_trigger = {**fills[4], "status": "not_by_book", "id": "wide-before", "t_d": START}
    report = run(3, fills + results + [wide, same_market_then_trigger], 42)
    assert report["sample_fills"] == 270 and report["status_counts"]["filled"] == 271
    assert report["verdict"] == "нет"
    assert report["criteria"]["rule_violations"]["result"] == "FAIL"
    info = report["diagnostics"]
    assert info["violation_count"] == 1 and info["violations"][0]["id"] == "0"
    assert info["not_by_book"] == 2 and info["wide_without_trigger_markets"] == ["m1000"]


def test_wrong_market_id_and_conflicting_outcome_and_cost_rejected():
    r = ticket(1, 44)
    with pytest.raises(ValueError, match="more than one paper fill"):
        run(1, [r, {**r, "id": "dup"}], 3)
    with pytest.raises(ValueError, match="conflicting official outcomes"):
        run(1, [r, outcome(r), outcome(r, won=False)], 3)
    with pytest.raises(ValueError, match="cost"):
        run(1, [{**r, "cost_usd": "3"}], 3)
    with pytest.raises(ValueError, match="lead 1 cluster"):
        run(1, [{**r, "cluster": "made-up"}], 3)


def test_stage_and_day_zero_filters_cannot_contribute_to_volume():
    r = ticket(1, 0)
    before = {**r, "t_d": START - 1}
    result = run(1, [before, {**r, "stage": "twin"}, {**r, "stage": "live"}], 5)
    assert result["sample_fills"] == 0
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("lead,delta", [(1, ".9999"), (2, "1.99999"), (3, "2.000001")])
def test_execution_delay_is_the_registered_rule(lead, delta):
    row = ticket(lead, 0)
    with pytest.raises(ValueError, match="delta_s"):
        run(lead, [{**row, "delta_s": delta}], 1)


def test_execution_and_outcome_cannot_be_observed_before_their_time():
    r = ticket(3, 0)
    assert evaluate(3, [r, outcome(r)], r["t_d"] + 1999, START)["pending_execution_ids"] == ["0"]
    at_fill = evaluate(3, [r, outcome(r)], r["t_d"] + 2000, START)
    assert at_fill["sample_fills"] == 1 and at_fill["unresolved_ids"] == ["0"]
    with pytest.raises(ValueError, match="execution after official resolution"):
        run(3, [r, outcome(r, when=r["t_d"] + 1999)], 1)
    with pytest.raises(ValueError, match="known before resolution"):
        run(3, [r, {**outcome(r), "known_at_ms": r["t_d"]}], 1)
    with pytest.raises(ValueError, match="order limit"):
        run(3, [{**r, "avg_px": ".97", "cost_usd": "9.71"}], 1)
    with pytest.raises(ValueError, match="limit inconsistent"):
        run(3, [{**r, "limit": ".97"}], 1)


def test_alternative_models_and_binance_diagnostics_cannot_affect_paper():
    r = ticket(1, 31)
    extras = [{**r, "type": "diagnostic_fill", "variant": "0.5s"}, outcome(r, won=False)]
    extras.extend({"type": "binance_trade", "ts_ms": START + n, "late": v}
                  for n, v in enumerate([True, False, False, False]))
    extras.extend({"type": "binance_second", "ts_ms": START + n, "closed_by": v}
                  for n, v in enumerate(["timer", "trade"]))
    result = run(1, extras, 1)
    diagnostics = result["diagnostics"]
    assert result["stats"]["filled_in_sample"] == 0
    assert diagnostics["alternative_models"]["0.5s"]["stats"]["losses"] == 1
    assert diagnostics["alternative_models"]["2s"]["stats"] is None
    assert diagnostics["late_binance_trade_fraction"] == .25
    assert diagnostics["timer_second_fraction"] == .5


def test_multilevel_fees_and_epoch_specific_rate():
    r = ticket(3, 0)
    r.update(avg_px=".95", fee_rate=".035", epoch=1,
             fill_levels=[{"price": ".94", "size": "5"}, [".96", "5"]])
    fee = D(".035") * 5 * (D(".94") * D(".06") + D(".96") * D(".04"))
    r.update(fee_usd=str(fee), cost_usd=str(D("9.5") + fee))
    assert run(3, [r, outcome(r)], 2)["stats"]["total_usd"] == pytest.approx(float(D(".5") - fee))
    with pytest.raises(ValueError, match="fee_usd inconsistent"):
        run(3, [{**r, "fee_usd": "0", "cost_usd": "9.5"}], 2)
    with pytest.raises(ValueError, match="execution level exceeds limit"):
        run(3, [{**r, "fill_levels": [[".97", "10"]]}], 2)
    with pytest.raises(ValueError, match="effective fee_rate"):
        run(3, [{key: value for key, value in r.items() if key != "fee_rate"}], 2)
    with pytest.raises(ValueError, match="fee_usd inconsistent"):
        run(3, [{**ticket(3, 1), "fee_usd": "0", "cost_usd": "9.6"}], 2)
