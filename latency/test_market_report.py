import json
import subprocess
import sys

import pytest

from latency.market_report import bucket_report, independent_events, market_text, settlement_complete


JOLTS = "jolts-job-openings-october-2026"
U3 = "november-unemployment-rate-2026"


def fixture(slug=JOLTS):
    event = independent_events()[slug]
    snap = {"slug": slug, "id": event["event_id"], "markets": []}
    tokens = {}
    for i, bucket in enumerate(event["markets"]):
        mid = bucket["market_id"]
        condition = bucket.get("condition_id") or bucket["conditionId"]
        for side in ("Yes", "No"):
            tid = bucket[side.lower() + "_token"]
            row = {"outcome": side, "event_slug": slug, "condition_id": condition, "market_id": mid}
            tokens[tid] = row
            row.update({"bid_status": "no_price_change_observed", "ask_status": "incomplete_coverage",
                        "old_ask_trade_status": "no_trade_observed", "baseline": {"ask": {"price": "0.2"}}})
            row["first_moved_bid"] = {"relative_ms": 10 * i, "coverage": "continuous",
                                      "from_price": "0.1", "price": "0.12"}
        snap["markets"].append({"id": mid, "conditionId": condition, "closed": True,
                                "outcomes": '["No","Yes"]',
                                "clobTokenIds": json.dumps([bucket["no_token"], bucket["yes_token"]]),
                                "outcomePrices": '["0","1"]' if i == 2 else '["1","0"]'})
    return {"event_slugs": [slug], "tokens": tokens, "status": "complete"}, snap


def test_pending_lists_all_eight_rows_and_never_substitutes_fastest():
    market, _ = fixture()
    assert not settlement_complete(market, {})
    text = market_text(market)
    assert "победитель ожидает подтверждения" in text and "мс" not in text
    rows = [line for line in bucket_report(market).splitlines() if line]
    assert len(rows) == 9
    for bucket, line in zip(independent_events()[JOLTS]["markets"], rows[1:], strict=True):
        assert bucket["market_id"] in line


def test_settled_uses_only_winning_yes_local_receipt_and_its_old_ask():
    market, snapshot = fixture()
    b = independent_events()[JOLTS]["markets"][2]
    for outcome in ("yes", "no"):
        m = market["tokens"][b[outcome + "_token"]]
        m["first_old_ask_trade"] = {"relative_ms": 19 if outcome == "yes" else 1, "price": "0.2",
                                    "size": "3.5", "side": "BUY", "coverage": "gap_before_or_at_receipt",
                                    "possible_first_relative_ms": [6, 19 if outcome == "yes" else 1],
                                    "received_ms": 1019 if outcome == "yes" else 1001, "exchange_ms": "1009"}
    snap = {JOLTS: snapshot}
    assert settlement_complete(market, snap)
    text = market_text(market, snap)
    assert "расчёт Gamma" in text and b["market_id"] in text
    assert "bid +20 мс" in text and "ask пропуск записи" in text
    assert "BUY по дорелизному ask +19 мс (пропуск, возможно от +6 мс) по 0.2 (размер 3.5, биржа +9 мс)" in text
    assert "+0 мс" not in text and "+1 мс" not in text


@pytest.mark.parametrize("mutate", [
    lambda s: s.update(id="1"),
    lambda s: s.update(slug=U3),
    lambda s: s["markets"].pop(),
    lambda s: s["markets"].append(s["markets"][2]),
    lambda s: s["markets"][2].update(closed=False),
    lambda s: s["markets"][0].update(closed="true"),
    lambda s: s["markets"][1].update(umaResolutionStatus="disputed"),
    lambda s: s["markets"][0].update(conditionId="0xdifferent"),
    lambda s: s["markets"][0].update(clobTokenIds='["1","2"]'),
    lambda s: s["markets"][1].update(outcomePrices='["0.001", "0.999"]'),
    lambda s: s["markets"][1].update(outcomePrices='["NaN", "1"]'),
    lambda s: s["markets"][2].update(outcomePrices='["1","0"]'),
    lambda s: s["markets"][0].update(outcomePrices='["0","1"]'),
    lambda s: s["markets"][1].update(outcomes='["Up","Down"]'),
    lambda s: s["markets"][1].update(outcomePrices='["1","0","0"]'),
    lambda s: s["markets"][1].update(clobTokenIds='["1","1"]'),
])
def test_incomplete_contradictory_or_live_prices_do_not_select_winner(mutate):
    market, snap = fixture()
    mutate(snap)
    assert not settlement_complete(market, {JOLTS: snap})
    assert "расчёт Gamma" not in market_text(market, {JOLTS: snap})


def test_extra_market_only_allows_closed_verified_loser():
    market, snap = fixture()
    unexpected = {"id": "7777", "conditionId": "0xextra", "closed": True, "umaResolutionStatus": "resolved",
                  "outcomes": ["Yes", "No"], "clobTokenIds": ["9871", "9872"], "outcomePrices": [0, 1]}
    snap["markets"].append(unexpected)
    assert settlement_complete(market, {JOLTS: snap})
    unexpected["outcomePrices"] = [1, 0]
    assert not settlement_complete(market, {JOLTS: snap})


def test_every_requested_event_must_settle():
    market, snap = fixture()
    other, second = fixture(U3)
    market["tokens"].update(other["tokens"])
    market["event_slugs"].append(U3)
    assert not settlement_complete(market, {JOLTS: snap})
    assert settlement_complete(market, {JOLTS: snap, U3: second})


def test_bad_capture_identity_keeps_settlement_but_does_not_attribute_times():
    market, snap = fixture()
    winner = independent_events()[JOLTS]["markets"][2]
    market["tokens"][winner["no_token"]]["outcome"] = "Yes"
    assert settlement_complete(market, {JOLTS: snap})
    text = market_text(market, {JOLTS: snap})
    assert winner["market_id"] in text and "нет записи" in text
    assert "мс" not in text


def test_empty_capture_still_reports_all_expected_groups_if_specified():
    market, _ = fixture()
    market["tokens"] = {}
    assert bucket_report(market).count("\n- ") == 8
    assert "0 из 8" in market_text(market)
    assert not settlement_complete({"tokens": {}}, {})


def test_old_ask_must_really_be_buy_of_positive_size_at_baseline():
    market, snap = fixture()
    row = market["tokens"][independent_events()[JOLTS]["markets"][2]["yes_token"]]
    trade = {"relative_ms": 14, "coverage": "continuous", "side": "BUY", "size": "3.2", "price": "0.2",
             "received_ms": 1014, "exchange_ms": 1007}
    for defect in ({"price": "0.19"}, {"side": "SELL"}, {"size": "0"}, {"size": "NaN"}):
        row["first_old_ask_trade"] = {**trade, **defect}
        assert "+14 мс" not in market_text(market, {JOLTS: snap})


def test_publication_is_provisional_and_conflicts_are_explicit(tmp_path):
    market, snap = fixture()
    mid = independent_events()[JOLTS]["markets"][0]["market_id"]
    with pytest.raises(ValueError, match="require a source"):
        bucket_report(market, published=[mid])
    with pytest.raises(ValueError, match="one published market"):
        bucket_report(market, published=[mid, mid], source="test")
    with pytest.raises(ValueError, match="one published market"):
        bucket_report(market, published=["999"], source="test")
    f = tmp_path / "result.json"
    f.write_text(json.dumps({"sides": {"market": market}}))
    cmd = [sys.executable, "-m", "latency.market_report", str(f), "--published-market", mid, "--source", "release.txt"]
    output = subprocess.check_output(cmd, text=True)
    assert "по предоставленной публикации release.txt, расчёт Gamma ожидается" in output
    assert not settlement_complete(market, None)
    gamma = tmp_path / "gamma.json"
    gamma.write_text(json.dumps(snap))
    final = subprocess.check_output(cmd + ["--gamma-json", str(gamma)], text=True)
    assert "расхождение с публикацией release.txt" in final and "bid +20 мс" in final.splitlines()[0]


def winner_sides(market):
    bucket = independent_events()[JOLTS]["markets"][2]
    return {s: market["tokens"][bucket[s.lower() + "_token"]] for s in ("Yes", "No")}


def protocol_trade(side, ms, price, effective):
    return {"received_ms": 1000 + ms, "relative_ms": ms, "exchange_ms": str(1000 + ms - 3),
            "side": side, "price": price, "effective_yes_price": effective, "size": "4",
            "coverage": "continuous", "monotonic_ns": ms * 1_000_000}


def test_first_threshold_trade_across_both_sides_uses_both_clocks_and_complementary_price():
    market, snap = fixture()
    rows = winner_sides(market)
    rows["Yes"]["first_protocol_trade"] = protocol_trade("BUY", 16, ".8", ".8")
    rows["No"]["first_protocol_trade"] = protocol_trade("SELL", 10, ".25", ".75")
    text = market_text(market, {JOLTS: snap})
    assert "приём +10 мс, биржа +7 мс, SELL NO, экв. YES 0.75, размер 4" in text
    assert "возможно от" not in text


@pytest.mark.parametrize("gap,uncertain", [([998, 1002], 0), ([1006, 1007], 6), ([1010, 1020], None)])
def test_gap_on_complementary_token_can_hide_earlier_trade(gap, uncertain):
    market, snap = fixture()
    rows = winner_sides(market)
    rows["No"]["first_protocol_trade"] = protocol_trade("SELL", 9, ".1", ".9")
    rows["Yes"].update(coverage_gaps_ms=[gap], protocol_trade_status="incomplete_coverage")
    text = market_text(market, {JOLTS: snap})
    if uncertain is None:
        assert "возможно от" not in text
    else:
        assert f"возможно от +{uncertain} мс" in text


def test_earlier_unclassified_other_token_is_not_overruled_by_clean_winner_receipt():
    market, snap = fixture()
    rows = winner_sides(market)
    rows["Yes"].update(first_protocol_trade=protocol_trade("BUY", 20, ".7", ".7"))
    rows["No"].update(first_unclassified_protocol_trade={"relative_ms": 4}, protocol_trade_status="incomplete_coverage")
    assert "возможно от +4 мс" in market_text(market, {JOLTS: snap})


@pytest.mark.parametrize("bad", [{"effective_yes_price": ".2"}, {"price": ".95", "effective_yes_price": ".95"},
                                 {"side": "SELL"}, {"size": "NaN"}, {"exchange_ms": "999"}])
def test_protocol_ignores_invalid_threshold_trades(bad):
    market, snap = fixture()
    rows = winner_sides(market)
    rows["Yes"]["first_protocol_trade"] = {**protocol_trade("BUY", 9, ".4", ".4"), **bad}
    text = market_text(market, {JOLTS: snap})
    assert "приём +9 мс" not in text
    assert "недостаточно данных" in text


def test_absent_threshold_print_needs_full_evidence_on_both_sides():
    market, snap = fixture()
    rows = winner_sides(market)
    for row in rows.values():
        row["protocol_trade_status"] = "no_trade_observed"
    assert "подходящих сделок не наблюдалось" in market_text(market, {JOLTS: snap})
    rows["No"]["protocol_trade_status"] = "incomplete_coverage"
    assert "недостаточно данных" in market_text(market, {JOLTS: snap})


def test_tape_to_report_winner_old_ask_and_earlier_complementary_print():
    from latency.market_capture import TokenTape

    market, snap = fixture()
    rows = winner_sides(market)
    for outcome, row in rows.items():
        tape = TokenTape(1000, outcome)
        book = {"event_type": "book", "timestamp": "998",
                "bids": [{"price": "0.2", "size": "3"}], "asks": [{"price": "0.4", "size": "5"}]}
        tape.accept(book, 999, 999000)
        if outcome == "Yes":
            tape.accept({**book, "timestamp": "1002", "bids": [{"price": "0.3", "size": "2"}]}, 1004, 1004000)
            tape.accept({"event_type": "last_trade_price", "timestamp": "1003", "side": "BUY",
                         "price": "0.4", "size": "3"}, 1008, 1008000)
        else:
            tape.accept({"event_type": "last_trade_price", "timestamp": "1002", "side": "SELL",
                         "price": "0.12", "size": "5"}, 1006, 1006000)
        tape.interrupt(1020)
        row.update(tape.summarize(990, 1020))
    summary = market_text(market, {JOLTS: snap})
    assert "bid +4 мс (0.2 → 0.3)" in summary
    assert "BUY по дорелизному ask +8 мс по 0.4 (размер 3, биржа +3 мс)" in summary
    assert "приём +6 мс, биржа +2 мс, SELL NO, экв. YES 0.88, размер 5" in summary
    assert "BUY YES — 3 акций, 1.2 USD" in summary
    assert "SELL NO — 5 акций, 4.40 USD" in summary
    assert summary.count("неполная запись") == 2  # fixture ends before T+10s


def test_utc_milliseconds_for_price_move_and_first_qualifying_trade():
    market, snap = fixture()
    rows = winner_sides(market)
    t = 1796137200000  # 2026-12-01T15:00:00.000Z
    rows["Yes"]["first_moved_bid"].update(received_ms=t+20, exchange_ms=str(t+11))
    trade = protocol_trade("SELL", 16, ".22", ".78")
    trade.update(received_ms=t+16, exchange_ms=str(t+7))
    rows["No"]["first_protocol_trade"] = trade
    result = market_text(market, {JOLTS: snap})
    assert "приём 2026-12-01T15:00:00.020Z, биржа 2026-12-01T15:00:00.011Z" in result
    assert "цена .22, приём 2026-12-01T15:00:00.016Z, биржа 2026-12-01T15:00:00.007Z" in result
    del rows["Yes"]["first_moved_bid"]["exchange_ms"]
    assert "приём 2026-12-01T15:00:00.020Z, биржа нет метки" in market_text(market, {JOLTS: snap})


def test_10s_executions_stay_separate_with_coverage_and_ambiguities():
    market, snap = fixture()
    rows = winner_sides(market)
    volume = {"messages": 2, "raw_shares": "21.25", "raw_effective_yes_usd": "17",
              "unclassified_messages": 0, "repeat_signatures": 0, "coverage": "continuous"}
    rows["Yes"]["protocol_volume_10s"] = volume
    rows["No"]["protocol_volume_10s"] = dict(volume, unclassified_messages=3, repeat_signatures=1, coverage="incomplete")
    text = market_text(market, {JOLTS: snap})
    for direction in ("BUY YES", "SELL NO"):
        assert direction + " — 21.25 акций, 17 USD" in text
    assert "34 USD" not in text and "Общий уникальный объём не установлен" in text
    assert "неполная запись, неопределённых сообщений 3, совпадений времени, цены и размера 1" in text
    rows["Yes"].pop("protocol_volume_10s")
    assert "BUY YES — данных нет" in market_text(market, {JOLTS: snap})


@pytest.mark.parametrize("late,warning", [(2001, True), (2000, False), (0, False)])
def test_subscription_start_separate_from_first_quote_latency_when_winner_pending(late, warning):
    market, _ = fixture()
    t = 1796137080000  # planned subscription 2 min before T
    market.update(subscriptions=[{"planned_ms": t, "sent_ms": t+late}], startup_late_ms=late)
    text = market_text(market)
    assert "победитель ожидает подтверждения" in text
    assert "Подписка запланирована на 2026-12-01T14:58:00.000Z" in text
    assert ("опоздание старта" in text) is warning
    assert ("До подписки рынок не наблюдался" in text) is warning


def test_legacy_capture_and_missing_subscription_keep_unknowns():
    from latency.market_report import subscription_note, utc_ms

    assert utc_ms("1e5000") == utc_ms("NaN") == utc_ms(None) == "нет метки"
    assert subscription_note({}) == ""
    assert subscription_note({"startup_late_ms": None, "subscriptions": []}) == "Отправка подписки не зафиксирована."
