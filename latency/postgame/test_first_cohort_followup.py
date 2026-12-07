import json
import sqlite3

import pytest

from .engine import CELLS
from .first_cohort_followup import report
from .first_day_audit import END, FIRST


def test_cohort_membership_late_receipts_and_revocation(tmp_path):
    root = tmp_path / "postgame"
    root.mkdir()
    cell, other = sorted(CELLS)[:2]
    with sqlite3.connect(root / "paper.sqlite") as db:
        db.executescript("""
            CREATE TABLE segments(id PRIMARY KEY,sha,through);
            CREATE TABLE capture_meter(name PRIMARY KEY,state);
            CREATE TABLE audit(seq INTEGER PRIMARY KEY,cid,at_ns,kind,cell,segment,body);
        """)
        for segment, through in [("01", END - 1), ("02", END + 50), ("03", END + 90)]:
            db.execute(
                "INSERT INTO segments VALUES(?,?,?)",
                (segment, f"digest-{segment}", through),
            )
            db.execute(
                "INSERT INTO capture_meter VALUES(?,?)",
                (segment, json.dumps({"first_book_ns": FIRST})),
            )

        def add(at, segment, c, cid, kind, **body):
            db.execute(
                "INSERT INTO audit(cid,at_ns,kind,cell,segment,body) VALUES(?,?,?,?,?,?)",
                (cid, at, kind, c, segment, json.dumps(body)),
            )

        def place(at, segment, c, cid):
            add(at, segment, c, cid, "placed", side="YES", price=".99", shares="5")

        def settle(at, segment, c, cid, shares, pnl, uncertain=False, winner="YES"):
            add(
                at,
                segment,
                c,
                cid,
                "settled",
                winner=winner,
                known_shares=shares,
                known_pnl=pnl,
                uncertain=uncertain,
                closed_ms=at // 1_000_000,
            )

        for c in (cell, other):
            place(FIRST, "01", c, "same")
            add(FIRST + 1, "01", c, "same", "eligible_print", fill="2")
            add(FIRST + 2, "01", c, "same", "censored", known_filled="2")
            settle(END, "02", c, "same", "2", ".02", uncertain=True)
        place(END - 2, "01", other, "zero")
        settle(END + 4, "02", other, "zero", "0", "0")
        place(END - 3, "01", other, "backdated-gap")
        add(END - 1, "03", other, "backdated-gap", "censored", known_filled="0")
        place(END - 3, "01", cell, "loss")
        add(END - 2, "01", cell, "loss", "eligible_print", fill="2")
        add(END + 2, "02", cell, "loss", "late_official_close", excluded_shares="1")
        settle(END + 3, "02", cell, "loss", "1", "-.99", winner="NO")
        place(END - 1, "01", cell, "first_fill_late")
        add(END, "02", cell, "first_fill_late", "eligible_print", fill="1")
        settle(END + 52, "03", cell, "first_fill_late", "1", ".01")
        place(END, "02", cell, "next_day")
        settle(END + 3, "02", cell, "next_day", "0", "0")
        add(END + 51, "03", None, "same", "outcome_conflict", winner="NO", gamma=False)
        for c in (cell, other):
            add(
                END + 51,
                "03",
                c,
                "same",
                "payout_revoked",
                former_net=".02",
                former_paid="50.02",
            )

    before = report("02", END + 52, root=root)
    assert before["unsealed_tail_ns"] == 2
    assert before["segment_engine_sha256"] == "digest-02"
    assert before["valid_late_settlement"]["cids"] == ["loss", "same", "zero"]
    assert before["valid_late_settlement"]["order_count"] == 4
    assert before["late_settlement_positive_confirmed_shares"]["order_count"] == 3
    assert before["late_settlement_zero_confirmed_shares"]["cids"] == ["zero"]
    assert before["late_payout_revoked"]["market_count"] == 0
    doc = report("03", END + 52, root=root)
    first, now = doc["first_day"], doc["as_observed"]
    assert first == before["first_day"]
    assert first["placed"]["order_count"] == 6
    assert first["confirmed_purchase"]["cids"] == ["loss", "same"]
    assert first["confirmed_purchase"]["order_count"] == 3
    assert first["execution_size_unknown"]["order_count"] == 2
    assert first["execution_size_unknown"]["cids"] == ["same"]
    assert first["cells"][cell]["confirmed_shares"] == "4"
    assert now["placed"] == first["placed"]
    assert now["execution_size_unknown"]["cids"] == ["backdated-gap", "same"]
    assert now["confirmed_purchase"]["cids"] == ["first_fill_late", "loss", "same"]
    assert now["conflicted_market_cids"] == ["same"]
    assert now["confirmed_loss"]["cids"] == ["loss"]
    assert now["cells"][cell]["realized_pnl_on_confirmed_shares_usd"] == "-0.99"
    assert now["cells"][cell]["officially_settled_confirmed_shares"] == "1"
    assert now["cells"][other]["officially_settled_confirmed_shares"] == "0"
    assert set(now["cells"]) == set(CELLS)
    assert doc["late_payout_revoked"]["order_count"] == 2
    assert doc["valid_late_settlement"]["cids"] == ["loss", "zero"]
    assert doc["late_settlement_positive_confirmed_shares"]["cids"] == ["loss"]
    assert doc["late_settlement_purchase_confirmed_on_first_day"]["cids"] == ["loss"]
    assert doc["late_settlement_amounts_by_cell"][cell] == dict(
        confirmed_shares="1",
        purchase_cost_usd="0.99",
        redemption_on_confirmed_shares_usd="0",
        realized_pnl_on_confirmed_shares_usd="-0.99",
    )
    assert set(doc["late_settlement_amounts_by_cell"]) == set(CELLS)
    assert all(
        row["cid"] != "next_day" and row["at_ns"] < END + 52
        for row in doc["late_events"]
    )
    assert {row["kind"] for row in doc["late_events"]} == {
        "settled",
        "eligible_print",
        "censored",
        "late_official_close",
        "outcome_conflict",
        "payout_revoked",
    }
    retro = [row for row in doc["late_events"] if row["effective_before_first_day_end"]]
    assert [(r["cid"], r["segment"], r["at_ns"]) for r in retro] == [
        ("backdated-gap", "03", END - 1)
    ]
    assert (
        report("03", END + 51, root=root)["as_observed"]["conflicted_market_cids"] == []
    )
    after = report("03", END + 53, root=root)
    assert after["late_settlement_positive_confirmed_shares"]["cids"] == [
        "first_fill_late",
        "loss",
    ]
    assert after["late_settlement_purchase_confirmed_on_first_day"]["cids"] == ["loss"]
    assert (
        after["late_settlement_amounts_by_cell"][cell][
            "redemption_on_confirmed_shares_usd"
        ]
        == "1"
    )
    assert after["capital_reversals"]["potentially_dependent_placements"]["cids"] == [
        "next_day"
    ]
    assert (
        after["capital_reversals"]["conditional_first_day_orders"]["order_count"] == 0
    )
    assert report("03", END + 20, root=root)["observation_through_segment"] == "02"
    with pytest.raises(ValueError, match="not sealed"):
        report("missing", END + 52, root=root)
    with pytest.raises(ValueError, match="does not cover"):
        report("01", END + 52, root=root)

    # The live model marks placements from the time of the *original credit*,
    # including a credit on a market outside the first-day cohort.
    third, fourth = sorted(CELLS)[2:4]
    with db:
        place(FIRST, "01", third, "early_credit")
        add(FIRST + 1, "01", third, "early_credit", "eligible_print", fill="1")
        settle(FIRST + 2, "01", third, "early_credit", "1", ".01")
        place(FIRST + 3, "01", third, "conditional_old")
        add(
            END + 1,
            "02",
            third,
            "conditional_old",
            "incomplete_trade",
            possible_volume="3",
        )
        add(
            END + 2,
            "02",
            third,
            "conditional_old",
            "incomplete_trade",
            possible_volume="2",
        )
        add(
            END + 51,
            "03",
            None,
            "early_credit",
            "outcome_conflict",
            winner="NO",
            gamma=False,
        )
        add(
            END + 51,
            "03",
            third,
            "early_credit",
            "payout_revoked",
            former_net=".01",
            former_paid="1",
        )
        place(END, "02", fourth, "outside_credit")
        add(END + 1, "02", fourth, "outside_credit", "eligible_print", fill="1")
        settle(END + 2, "02", fourth, "outside_credit", "1", ".01")
        place(END + 3, "02", fourth, "outside_dependent")
        add(
            END + 51,
            "03",
            None,
            "outside_credit",
            "outcome_conflict",
            winner="NO",
            gamma=False,
        )
        add(
            END + 51,
            "03",
            fourth,
            "outside_credit",
            "payout_revoked",
            former_net=".01",
            former_paid="1",
        )
    result = report("03", END + 52, root=root)
    capital = result["capital_reversals"]
    assert capital["conditional_first_day_orders"]["cids"] == ["conditional_old"]
    assert capital["potentially_dependent_placements"]["by_cell"][fourth] == [
        "outside_dependent"
    ]
    assert "outside_credit" in {
        row["cid"] for row in capital["reversed_positive_credits"]
    }
    assert [
        x["kind"] for x in result["late_events"] if x["cid"] == "conditional_old"
    ] == ["incomplete_trade"]
    with db:
        place(END + 70, "03", third, "conditional_old")
    with pytest.raises(ValueError, match="Duplicate placement"):
        report("03", END + 71, root=root)
