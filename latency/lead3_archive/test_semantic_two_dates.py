from decimal import Decimal

from .semantic_two_dates import ordered_report


def test_cutoff_orders_simultaneous_decisions_by_condition_and_includes_last_loss():
    def fill(cid, won):
        return dict(
            utc="2026-08-19T15:15:35Z",
            cid=cid,
            slug=cid,
            status="filled",
            won=won,
            cost_usd="10.003",
            fee_usd="0.003",
            shares="10.5",
            bbo_match=True,
        )

    rows = [fill("c", True), fill("b", False), fill("a", True)]
    result = ordered_report(rows, loss_limit=1)
    assert result["cutoff_cid"] == "b"
    assert result["trigger_attempts"] == result["fills"] == 2
    assert result["wins"] == result["losses"] == 1
    assert Decimal(result["net_before_cutoff_fill_usd"]) == Decimal(".497")
    assert Decimal(result["net_pnl_usd"]) == Decimal("-9.506")
    assert Decimal(result["fees_included_usd"]) == Decimal(".006")
