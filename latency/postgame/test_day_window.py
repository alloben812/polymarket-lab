from decimal import Decimal as D
import json

import pytest

from . import day_window
from .capture import Segment
from .day_window import END, START, report
from .engine import Engine, NS
from .first_day_audit import FIRST
from .service import apply_sealed
from .test_engine import BASE, CELL, delta, row, seeds, trade


def write_segment(root, anchor, events):
    """Use the live recorder's file format, shifting test game and receipt clocks together."""
    shift = anchor - BASE
    segment = Segment(root / "segments", events[0]["recv_ns"] + shift)
    for event in events:
        event = dict(event)
        event["recv_ns"] += shift
        for field in ("game_start_ms", "closed_ms"):
            if field in event:
                event[field] += shift // 10**6
        segment.put(event["recv_ns"], event["recv_ns"], [event])
    segment.seal()
    return segment.path.name


@pytest.fixture
def captured(tmp_path, request):
    (tmp_path / "segments").mkdir()
    write_segment(tmp_path, FIRST, [row("book", 0, cid="absent")])
    # Five of the old order's shares are bought just before day two. A sixth
    # is bought exactly at the opening boundary, then all six settle together.
    cutoff = getattr(request, "param", 311)
    early = seeds() + [
        delta(250, ".98", "40"),
        trade(309, ".994", "15"),
        trade(310, ".994", "1"),
        row("heartbeat", 311),
        row(
            "settlement",
            311,
            winner_token="mA",
            closed_ms=(BASE + cutoff * NS) // 10**6,
        ),
    ]
    partial = write_segment(tmp_path, START - 310 * NS, early)
    # A new order is placed within day two, but this print is exactly at its
    # exclusive end. It and the subsequent settlement belong to the next day.
    late = seeds("n") + [
        delta(250, ".98", "40", "nA"),
        row("heartbeat", 301),
        trade(302, ".994", "15", "nA"),
        row(
            "settlement",
            303,
            cid="n",
            winner_token="nA",
            closed_ms=(BASE + 303 * NS) // 10**6,
        ),
    ]
    last = write_segment(tmp_path, END - 302 * NS, late)
    with Engine(tmp_path / "paper.sqlite") as engine:
        apply_sealed(tmp_path, engine)
    return tmp_path, partial, last


def test_old_fill_settles_on_second_day_and_close_is_exclusive(captured):
    root, _, _ = captured
    doc = report(root)
    assert (doc["start_utc"], doc["end_utc"]) == (
        "2026-12-02T03:14:01.531592000Z",
        "2026-12-03T03:14:01.531592000Z",
    )
    assert doc["elapsed_window_complete"] and doc["unsealed_tail_ns"] == 0
    assert len(doc["cells"]) == 8
    cell = doc["cells"][CELL]
    assert cell["opening"]["known_shares"] == 5 and cell["opening"]["live_orders"] == 1
    assert cell["carried"]["placements"] == 0 and cell["new"]["placements"] == 1
    assert cell["carried"]["shares_bought"] == 1 and cell["new"]["shares_bought"] == 0
    assert cell["carried"]["settled_shares_bought_before_window"] == 5
    assert cell["carried"]["settled_shares_bought_in_window"] == 1
    assert cell["carried"]["redemption_on_known_shares_usd"] == 6
    assert cell["carried"]["realized_known_pnl_usd"] == D(".030")
    assert cell["new"]["settlements"] == 0 and cell["closing"]["live_orders"] == 1
    assert doc["capture"]["prints"] == 1
    # One connected second after the open and one up to the exclusive end.
    assert doc["capture"]["confirmed_ns"] == 2 * NS


def test_fixed_partial_receipt_preserves_unsealed_tail(captured):
    root, partial, _ = captured
    doc = report(root, last_segment=partial)
    assert (
        not doc["elapsed_window_complete"]
        and doc["last_sealed_event_before_end_ns"] == START + NS
    )
    assert doc["unsealed_tail_ns"] == END - START - NS
    assert doc["capture"]["confirmed_ns"] == NS
    assert doc["last_confirmed_wire_ns"] == START + NS
    assert doc["unconfirmed_within_observed_span_ns"] == 0
    assert doc["cells"][CELL]["new"]["placements"] == 0
    with pytest.raises(ValueError, match="not sealed"):
        report(root, last_segment="missing")


def test_day_entirely_after_last_seal_requires_clock_close_and_has_no_coverage(
    tmp_path, monkeypatch
):
    (tmp_path / "segments").mkdir()
    write_segment(tmp_path, FIRST, [row("book", 0, cid="absent")])
    old = seeds() + [delta(250, ".98", "40"), trade(309, ".994", "15")]
    last = write_segment(tmp_path, START - 400 * NS, old)
    last_wire = START - 91 * NS
    with Engine(tmp_path / "paper.sqlite") as engine:
        apply_sealed(tmp_path, engine)

    for now in (START - NS, START, END - 1):
        monkeypatch.setattr(day_window, "time_ns", lambda: now)
        with pytest.raises(ValueError, match="window has not ended"):
            report(tmp_path, last_segment=last)

    monkeypatch.setattr(day_window, "time_ns", lambda: END)
    doc = report(tmp_path, last_segment=last)
    assert doc["calendar_window_complete"] and not doc["elapsed_window_complete"]
    assert doc["capture"] == {"books": 0, "prints": 0, "gaps": 0, "confirmed_ns": 0}
    assert doc["unsealed_tail_ns"] == END - START
    assert doc["unsealed_tail_after_utc"] == doc["start_utc"]
    assert doc["unconfirmed_within_observed_span_ns"] == 0
    assert doc["last_sealed_event_in_window_ns"] is None
    assert doc["last_sealed_event_before_end_ns"] == doc["last_confirmed_wire_ns"] == last_wire
    assert doc["ledger_through_segment"] == last
    assert doc["coverage_boundary_segments"] == [None, None]
    assert len(doc["cells"]) == 8
    for cell in doc["cells"].values():
        assert cell["economics_status"] == "unknown_no_window_coverage"
        assert cell["opening"] is cell["closing"] is cell["realized_pnl_usd"] is None
        assert not any(cell["recorded"]["carried"].values())
        assert not any(cell["recorded"]["new"].values())
    assert doc["cells"][CELL]["last_observed_state"]["known_shares"] == 5


@pytest.mark.parametrize("captured", [308], indirect=True)
def test_late_official_close_excludes_old_and_new_prints(captured):
    root, _, _ = captured
    cell = report(root)["cells"][CELL]
    assert cell["opening"]["known_shares"] == 5
    assert cell["carried"]["shares_bought"] == 1
    assert cell["carried"]["shares_excluded_on_official_close"] == 6
    assert cell["carried"]["excluded_shares_bought_before_window"] == 5
    assert cell["carried"]["redemption_on_known_shares_usd"] == 0
    assert cell["carried"]["realized_known_pnl_usd"] == 0


def test_partial_catalog_tail_after_gap_uses_last_actual_wire(tmp_path):
    (tmp_path / "segments").mkdir()
    write_segment(tmp_path, FIRST, [row("book", 0, cid="absent")])
    write_segment(tmp_path, START, [row("heartbeat", 0), row("heartbeat", 2)])
    last = write_segment(
        tmp_path,
        START,
        [
            row("gap", 2, cid=None, reason="no_receipts", since_ns=START + 2 * NS),
            row(
                "market",
                6,
                cid="absent",
                tokens=["a", "b"],
                event_id="synthetic",
                sport="tennis",
                game_start_ms=BASE // 10**6,
                tick_size=".001",
            ),
        ],
    )
    with Engine(tmp_path / "paper.sqlite") as engine:
        apply_sealed(tmp_path, engine)
    doc = report(tmp_path, last_segment=last)
    assert doc["unsealed_tail_ns"] == END - START - 6 * NS
    assert doc["last_confirmed_wire_ns"] == START + 2 * NS
    assert doc["end_minus_last_confirmed_wire_ns"] == END - START - 2 * NS
    assert doc["capture"]["confirmed_ns"] == 2 * NS


def test_revocation_withholds_affected_economics_and_keeps_coverage(captured):
    import sqlite3

    root, partial, _ = captured
    with sqlite3.connect(root / "paper.sqlite") as db:
        db.execute(
            "INSERT INTO audit(cid,at_ns,kind,cell,segment,body) VALUES(?,?,?,?,?,?)",
            (
                "m",
                START + NS,
                "payout_revoked",
                CELL,
                partial,
                json.dumps({"former_net": "0.030"}),
            ),
        )
    doc = report(root)
    assert (
        doc["cells"][CELL]["economics_status"] == "withheld_official_outcome_conflict"
    )
    assert "carried" not in doc["cells"][CELL] and doc["capture"]["prints"] == 1
    assert sum(c["economics_status"] == "observed" for c in doc["cells"].values()) == 7
