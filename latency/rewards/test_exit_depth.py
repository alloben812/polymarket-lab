from unittest.mock import patch

import pytest

from . import exit_depth as e


def position(**kwargs):
    return dict(
        dict(cid="market", cost_usd=2.5, yes_shares=0, no_shares=5, uncertain=False),
        **kwargs,
    )


def book(**kwargs):
    return dict(
        dict(
            yes_book={"bids": [["0.7", "100"]]},
            no_book={"bids": [["0.21", "10"], ["0.30", "2"]]},
            source="minute_sweep",
            first_ms=267000,
            book_ms=268000,
            valid=True,
        ),
        **kwargs,
    )


def test_bids_are_on_held_no_token_and_fee_is_per_level():
    a = e.value_position(position(), book(), 0.05, 260000)
    assert a["status"] == "complete"
    assert a["outcomes"]["no"]["depth_used"] == [
        {"price": 0.30, "shares": 2},
        {"price": 0.21, "shares": 3},
    ]
    assert a["outcomes"]["no"]["vwap"] == pytest.approx(1.23 / 5)
    assert a["gross_pnl_usd"] == pytest.approx(-1.27)
    fee = round(0.05 * 2 * 0.30 * 0.70, 5) + round(0.05 * 3 * 0.21 * 0.79, 5)
    assert a["taker_fee_usd"] == pytest.approx(fee)
    assert a["net_pnl_usd"] == pytest.approx(-1.27 - fee)
    assert a["net_proceeds_usd"] == pytest.approx(1.23 - fee)


@pytest.mark.parametrize("bids,priced", [([["0.21", "1"]], 1), ([], 0)])
def test_known_insufficient_depth_is_not_full_proceeds(bids, priced):
    a = e.value_position(
        position(), book(no_book={"bids": bids}, valid=bool(bids)), 0, None
    )
    assert a["status"] == "insufficient_bids"
    assert a["outcomes"]["no"]["priced_shares"] == priced
    assert a["outcomes"]["no"]["unpriced_shares"] == 5 - priced
    assert a["gross_proceeds_usd"] is None


def test_uncertainty_missing_book_fee_and_asof():
    assert (
        e.value_position(position(uncertain=True), book(), 0, None)["status"]
        == "uncertain_position"
    )
    assert e.value_position(position(), None, 0, None)["status"] == "missing_book"
    assert (
        e.value_position(position(), book(), 0, 267000)["status"]
        == "book_before_or_at_last_fill"
    )
    assert (
        e.value_position(position(), book(valid=False), 0, None)["status"]
        == "invalid_book"
    )
    a = e.value_position(position(), book(), None, None)
    assert a["gross_proceeds_usd"] == pytest.approx(1.23)
    assert a["net_pnl_usd"] is None


def test_endpoint_aggregation_missing_and_unheld_are_different(tmp_path):
    models = {
        "P": {"open_inventory": [position()]},
        "O": {"open_inventory": [position(), position(cid="missing")]},
        "flat": {"open_inventory": []},
        "gap": {"open_inventory": None},
    }
    with patch.object(
        e, "exit_books", return_value=({"market": book()}, {"market": 0})
    ):
        a = e.report_exit_depth(tmp_path, models, 5)
    assert a["P"]["net_pnl_usd"] == pytest.approx(-1.27)
    assert a["O"]["net_pnl_usd"] is None and a["O"]["fully_priced_positions"] == 1
    assert a["flat"]["net_pnl_usd"] == 0 and a["gap"]["net_pnl_usd"] is None
    assert a["P"]["as_of_ms"] == 300000


def test_snapshot_sealed_after_endpoint_and_older_probe(tmp_path):
    import json
    from contextlib import nullcontext

    for directory in ("slots", "minutes"):
        (tmp_path / directory).mkdir()
    seal = tmp_path / "slots/4.json"
    path = tmp_path / "minutes/4.jsonl.zst"
    path.touch()
    row = dict(book()["no_book"])
    pair = dict(
        yes_book=row, no_book=row, book_valid=True, book_first_ms=288000, book_ms=290000
    )
    probe = {"market": dict(book_ms=269000, yes_book=row, no_book=row)}
    with (
        patch.object(
            e, "read_receipt", return_value={"finished_ms": 270000}
        ) as receipt,
        patch.object(e, "read_sample", return_value=probe),
        patch.object(
            e, "read_snapshot", return_value={"markets": {"market": pair}}
        ) as reader,
        patch.object(e, "records", return_value=nullcontext([])),
    ):
        seal.write_text(json.dumps({"finished_ms": 300001}))
        books, _ = e.exit_books(tmp_path, 5, {"market"})
        reader.assert_not_called()
        assert books["market"]["source"] == "half_minute_probe"
        receipt.return_value = {"finished_ms": 300000}
        assert not e.exit_books(tmp_path, 5, {"market"})[0]
        seal.write_text(json.dumps({"finished_ms": 295000}))
        books, _ = e.exit_books(tmp_path, 5, {"market"})
        assert books["market"]["source"] == "minute_sweep"


def test_unknown_official_fee_flag_keeps_missing_rate_unknown():
    assert e.market_rate({}) is None
    assert e.market_rate({"feeSchedule": {}}) is None
    assert e.market_rate({"feesEnabled": True}) is None
    assert e.market_rate({"feesEnabled": False}) == 0
    assert e.market_rate({"feeSchedule": {"rate": "0.05"}}) == 0.05


def test_markdown_shows_unpriced_shares_vwap_and_separate_net_proceeds(tmp_path):
    models = {"P": {"open_inventory": [position()]}, "O": {"open_inventory": []}}
    depth = book(no_book={"bids": [["0.21", "2"]]})
    with patch.object(e, "exit_books", return_value=({"market": depth}, {"market": 0})):
        report = e.markdown(e.report_exit_depth(tmp_path, models, 5))
    assert "| P | market | NO | 5,000 | 2,000 | 3,000 | 0,2100 |" in report
    assert "00:04:27.000–00:04:28.000" in report
    assert "| P | 0/1 | н/д" in report
    assert "Выручка после комиссии" in report and "Результат после комиссии" in report
