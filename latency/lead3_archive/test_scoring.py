import pytest

from latency.lead3_archive.scoring import START, DAY, summarize


def fill(i, day=0, won=True):
    td = START + day * DAY + i * 5000
    return dict(
        t_d=td,
        condition_id=f"m{i:04}",
        asset=f"asset{i % 5}",
        end_ms=td + 1800000,
        token="Y",
        books={
            "Y": {"asks": [[".96", "20"]], "bids": [[".95", "50"]]},
            "N": {"asks": [[".05", "50"]], "bids": [[".04", "20"]]},
        },
        ask_at_trigger=".96",
        bid_at_trigger=".95",
        ask_size_usd_at_trigger="19.20",
        status="filled",
        shares="10",
        cost_usd="9.60384",
        avg_px=".96",
        won=won,
    )


def score(rows, **kwargs):
    return summarize(
        rows,
        coverage_complete=kwargs.pop("coverage_complete", True),
        bbo_matched=kwargs.pop("bbo_matched", 97),
        bbo_checked=100,
        **kwargs,
    )


def test_fourth_loss_stops_chronologically_and_gates_override():
    rows = [fill(i, won=False) for i in reversed(range(5))]
    r = score(rows)
    assert r["verdict"] == "ARCHIVE-FAIL" and r["sample"]["filled"] == 4
    assert len(r["losing_tickets"]) == 4 and r["full_archive"]["losses"] == 5
    assert r["losing_tickets"][0]["asset_day"] == "2026-08-17"
    assert score(rows, bbo_matched=96)["verdict"] == "INCONCLUSIVE"
    assert score(rows, coverage_complete=False)["verdict"] == "INCONCLUSIVE"


def test_volume_freezes_valid_prefix_and_violations_can_fail():
    rows = [fill(i, i // 5) for i in range(310)]
    r = score(rows)
    assert r["verdict"] == "ARCHIVE-PASS"
    assert r["sample"]["filled"] == 270 and r["full_archive"]["filled"] == 310
    assert r["sample"]["mean_usd"] == pytest.approx(0.39616)
    assert r["sample"]["lower90"] == pytest.approx(0.39616)
    rows[0]["bid_at_trigger"] = ".91"
    r = score(rows)
    assert (
        r["verdict"] == "ARCHIVE-FAIL" and r["rule_violations"][0]["market"] == "m0000"
    )
    assert r["sample"]["filled"] == 270


def test_unknown_outcome_and_missed_returns_are_separate():
    rows = [
        fill(0, won=None),
        dict(fill(1), status="missed"),
        dict(fill(2), status="below_min", won=False),
        dict(fill(3), status="not_by_price"),
    ]
    r = score(rows)
    assert r["sample"]["filled"] == 0 and r["unresolved_markets"] == ["m0000"]
    assert r["missed_fraction"] == pytest.approx(2 / 3)
    assert r["hypothetical_missed_tickets"] == 2
    assert r["hypothetical_missed_pnl_usd"] == pytest.approx(10 / 0.96 - 20 - 2 * 0.004)


def test_utc_order_coverage_horizon_and_new_york_enddate():
    raw = fill(1)
    raw["cluster"] = "asset1 2026-08-18"
    with pytest.raises(ValueError, match="endDate ET"):
        score([raw])
    with pytest.raises(ValueError, match="out of order"):
        score([fill(2), fill(1)], ordered=True)
    with pytest.raises(ValueError, match="duplicate"):
        score([fill(1), fill(1)])
    with pytest.raises(ValueError, match="outside"):
        score([fill(0, 45)], as_of_ms=START + 44 * DAY)


def test_same_poll_after_last_needed_ticket_cannot_reverse_verdict():
    rows = [fill(i, i // 5, won=i >= 3) for i in range(271)]
    rows[-1]["t_d"] = rows[-2]["t_d"]
    rows[-1]["won"] = False
    report = score(rows)
    assert report["sample"]["filled"] == 270
    assert report["sample"]["losses"] == 3
    assert report["full_archive"]["losses"] == 4
    assert report["verdict"] == "ARCHIVE-PASS"
    assert report["sample_cutoff_market"] == rows[-2]["condition_id"]
