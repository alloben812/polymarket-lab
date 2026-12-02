from contextlib import closing
import json

import pytest

from . import quoter
from .paper_day_coverage import audit_day, sample_counts
from .quoter_engine import initial_state, summary
from .quoter_store import database, pack


def test_shared_market_minute_with_disagreeing_queues_and_absent_orders():
    # Same CID one minute later is a new observation. Queue disagreement is counted once.
    both, mixed, unknown, ended, single, idle, unsampled = [
        (1, cid) for cid in "abcdef"
    ] + [(2, "a")]
    roster = {both, mixed, unknown, ended, single, idle, unsampled}
    p = {both: "known", mixed: "unknown", unknown: "unknown", ended: "no_live_order"}
    o = {both: "known", mixed: "known", unknown: "unknown", single: "unknown"}
    report = sample_counts(
        roster, {"P": set(p) | {unsampled}, "O": set(o)}, {"P": p, "O": o}
    )
    assert report["sample_union"] == 5
    assert report["sample_intersection"] == 3
    assert report["sample_union_by_measurement"] == dict(
        only_known=2, only_unknown=2, known_and_unknown=1
    )
    assert report["neither_placed"] == 1
    assert report["models"]["P"]["placed_without_sample"] == 1
    assert report["models"]["P"]["known_including_no_live_order"] == 2
    assert report["models"]["P"]["no_live_order"] == 1
    assert sum(row["cid_minutes"] for row in report["joint"]) == len(roster)


def test_second_report_uses_only_the_requested_account_day(
    tmp_path, monkeypatch, capsys
):
    home = tmp_path / "quoter"
    home.mkdir()
    monkeypatch.setattr(quoter, "ROOT", tmp_path)
    monkeypatch.setattr(quoter, "HOME", home)
    campaign_start = 10_031  # Preserve the minute of launch even away from midnight.
    start = campaign_start + 1440
    end = start + 1440
    (home / "campaign.json").write_text(json.dumps({"start_minute": campaign_start}))
    absent = pack({"rows": [], "roster": []})
    audit = pack(
        dict(
            summary=summary(initial_state(), start * 60_000),
            inputs=[],
            public_prints_available=True,
            boundary_prints_ignored=0,
            unmatched_markets=[],
        )
    )
    with closing(database(home / "paper.sqlite")) as db, db:
        db.executemany(
            "INSERT INTO accounted VALUES (?,?,?)",
            ((t, pack([]), audit) for t in range(start - 1, end + 1)),
        )
        db.executemany(
            "INSERT INTO decisions VALUES (?,?,?,?)",
            (
                (
                    t,
                    t * 60_000 - 1,
                    "out_of_window" if t in (start - 1, end) else "missing_recent_book",
                    absent,
                )
                for t in range(start - 1, end + 1)
            ),
        )
    command = ["report", "--day", "2"]
    quoter.main(command)
    report = json.loads(capsys.readouterr().out)
    assert report["coverage"]["accounted_minutes"] == 1440
    assert report["decisions"] == {"missing_recent_book": 1440}
    selections = report["period_detail"]["selection_capital"]
    assert (selections["start_minute"], selections["end_exclusive_minute"]) == (
        start,
        end,
    )
    assert selections["off_hour_launch"] is None
    assert selections["models"]["P"]["scheduled_hours"] == 24

    with closing(database(home / "paper.sqlite")) as db, db:
        db.execute("DELETE FROM accounted WHERE minute=?", (end - 1,))
    with pytest.raises(SystemExit) as declined:
        quoter.main(command)
    assert declined.value.code == 2 and "1439/1440" in capsys.readouterr().err
    with pytest.raises(ValueError, match="Campaign day 2 .*1439/1440"):
        audit_day(tmp_path, "A", day=2)
