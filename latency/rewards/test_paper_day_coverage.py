from contextlib import closing
import json

import pytest
import zstandard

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


@pytest.fixture
def sparse_paper_day(tmp_path):
    start = 10001
    end = start + 1440
    home = tmp_path / "quoter"
    for directory in (
        home,
        tmp_path / "slots",
        tmp_path / "minutes",
        tmp_path / "trades",
    ):
        directory.mkdir()
    (home / "campaign.json").write_text(json.dumps({"start_minute": start}))

    def print_doc(t):
        return dict(
            minute=t,
            complete=True,
            sealed_at_ms=(t + 2) * 60000,
            bracket_older_s=t * 60 - 1,
            bracket_latest_s=(t + 1) * 60,
        )

    def write_trade(t, **changes):
        receipt = {**print_doc(t), **changes}
        compressed = zstandard.ZstdCompressor().compress(json.dumps(receipt).encode())
        (tmp_path / "trades" / f"{t}.json.zst").write_bytes(compressed)

    def write_slot(t, **coverage):
        (tmp_path / "slots" / f"{t}.json").write_text(
            json.dumps(dict(minute=t, **coverage))
        )

    def ledger(available, sealed=None):
        return pack(
            dict(
                public_prints_available=available,
                print_sealed_ms=sealed,
                unmatched_markets=["m"] if not available else [],
                targeted_pairs_before_cutoff=0,
            )
        )

    quoted = start + 1
    empty = start + 2
    write_slot(start, reason="disk_guard", complete=False)
    for t, listed, pairs in ((quoted, 3, 2), (empty, 0, 0)):
        write_slot(
            t,
            eligible=listed,
            both_books=pairs,
            universe_closed=True,
            multi_closed=True,
        )
        (tmp_path / "minutes" / f"{t}.jsonl.zst").touch()
        write_trade(t)
    with closing(database(home / "paper.sqlite")) as db, db:
        decision = pack(dict(roster=[], rows=[]))
        db.executemany(
            "INSERT INTO decisions VALUES(?,?,?,?)",
            ((t, t * 60000 - 1, "saved", decision) for t in range(start - 1, end + 1)),
        )
        missing = ledger(False)
        db.executemany(
            "INSERT INTO accounted VALUES(?,?,?)",
            (
                (
                    t,
                    pack([]),
                    ledger(True, print_doc(t)["sealed_at_ms"])
                    if t == quoted
                    else missing,
                )
                for t in range(start - 1, end + 1)
            ),
        )
        db.executemany(
            "INSERT INTO breadth VALUES(?,?,?)",
            ((t, 0, pack({})) for t in range(start, end) if t not in (quoted, empty)),
        )
        db.executemany(
            "INSERT INTO breadth VALUES(?,?,?)",
            [
                (quoted, 1, pack(dict(listed=3, scored=1, unknown=2))),
                (empty, 1, pack(dict(listed=0, scored=0, unknown=0))),
            ],
        )

    return start, end, write_trade, write_slot


def test_audit_day_counts_missing_inputs(tmp_path, sparse_paper_day):
    start, end, _, _ = sparse_paper_day
    empty = start + 2
    report = audit_day(tmp_path, "A")
    assert report["accounted_minutes"] == 1440
    assert report["decisions"] == {"saved": 1440}
    assert report["no_raw_book_reason"] == {"no_slot_receipt": 1437, "disk_guard": 1}
    assert report["book_coverage"]["raw_minutes"] == 2
    assert report["book_coverage"]["missing_raw_minutes"] == 1438
    assert report["book_coverage"]["paired_cid_minutes"] == 2
    assert report["book_coverage"]["zero_pair_minutes"] == 1
    assert report["tape"] == dict(
        complete_minutes=2,
        missing_receipt_minutes=1438,
        available_at_accounting=1,
        sealed_but_unavailable_at_accounting_minutes=1,
        minutes_with_unmatched_watched_markets=1439,
        unmatched_watched_cid_minutes=1439,
    )
    assert report["tape_edges"] == dict(first=None, last=None)
    unavailable = {
        row["minute"]: row["eventually_sealed_ms"]
        for row in report["tape_unavailable_at_accounting"]
    }
    assert unavailable[start] is None and unavailable[end - 1] is None
    assert unavailable[empty] == (empty + 2) * 60000
    assert report["observed_competition_across_listed_markets"] == dict(
        minutes=1440,
        listed=3,
        score_known=1,
        score_unknown=2,
        minutes_with_counts=2,
        minutes_with_empty_payload=1438,
        minutes_not_yet_accounted_by_base=0,
        confirmed_empty_listing_minutes=1,
    )
    assert report["probe_minute_states"] == {"no_receipt": 1440}


def test_audit_day_rejects_contradictory_input_receipts(tmp_path, sparse_paper_day):
    start, _, write_trade, _ = sparse_paper_day
    quoted = start + 1
    # A claimed seal must exist. Losing it cannot turn a confirmed tape into an ordinary gap.
    tape_file = tmp_path / "trades" / f"{quoted}.json.zst"
    tape_file.unlink()
    with pytest.raises(ValueError, match="Accounted public tape is missing"):
        audit_day(tmp_path, "A")
    write_trade(quoted, bracket_latest_s=quoted * 60)
    with pytest.raises(ValueError, match="Public tape not confirmed"):
        audit_day(tmp_path, "A")
    write_trade(quoted)
    # An archived minute without its slot proof is also inconsistent.
    orphan = tmp_path / "minutes" / f"{start + 3}.jsonl.zst"
    orphan.touch()
    with pytest.raises(ValueError, match="Book file and coverage disagree"):
        audit_day(tmp_path, "A")
    orphan.unlink()
    slot = tmp_path / "slots" / f"{start + 3}.json"
    slot.write_text("null")
    with pytest.raises(ValueError, match="Invalid book receipt"):
        audit_day(tmp_path, "A")
    slot.unlink()


def test_audit_day_checks_base_ledger_and_each_breadth_denominator(
    tmp_path, sparse_paper_day
):
    start, end, _, _ = sparse_paper_day
    quoted, empty = start + 1, start + 2
    home = tmp_path / "quoter"
    # B can account its day before A. If only one half of A's transaction exists,
    # its missing breadth is corruption even when we're reporting B.
    variant = home / "variants" / "B"
    variant.mkdir(parents=True)
    (variant / "campaign.json").write_bytes((home / "campaign.json").read_bytes())
    with (
        closing(database(home / "paper.sqlite")) as base,
        closing(database(variant / "paper.sqlite")) as other,
    ):
        base.backup(other)
    with closing(database(home / "paper.sqlite")) as base, base:
        base.execute("DELETE FROM breadth WHERE minute=?", (end - 1,))
    for account in ("A", "B"):
        with pytest.raises(
            ValueError, match=f"Base account and breadth ledger disagree at {end - 1}"
        ):
            audit_day(tmp_path, account)
    with closing(database(home / "paper.sqlite")) as base, base:
        base.execute("DELETE FROM accounted WHERE minute=?", (end - 1,))
    waiting = audit_day(tmp_path, "B")["observed_competition_across_listed_markets"]
    assert (
        waiting["minutes"] == 1439 and waiting["minutes_not_yet_accounted_by_base"] == 1
    )
    # A per-minute imbalance cannot cancel against a different minute's error.
    with closing(database(home / "paper.sqlite")) as db, db:
        db.execute(
            "UPDATE breadth SET totals=? WHERE minute=?",
            (pack(dict(listed=2, scored=1, unknown=2)), quoted),
        )
        db.execute(
            "UPDATE breadth SET totals=? WHERE minute=?",
            (pack(dict(listed=1, scored=0, unknown=0)), empty),
        )
    with pytest.raises(
        ValueError, match=f"Competition-score coverage inconsistent at {quoted}"
    ):
        audit_day(tmp_path, "B")


def test_complete_tape_keeps_published_coverage_fields(tmp_path, sparse_paper_day):
    start, end, write_trade, write_slot = sparse_paper_day
    for t in range(start, end):
        if t not in (start + 1, start + 2):
            write_slot(t, reason="protected_macro_window", complete=False)
            write_trade(t)
    report = audit_day(tmp_path, "A")
    assert report["tape"] == dict(
        complete_minutes=1440,
        available_at_accounting=1,
        minutes_with_unmatched_watched_markets=1439,
        unmatched_watched_cid_minutes=1439,
    )
    assert report["tape_edges"]["first"]["minute"] == start
    assert report["tape_edges"]["last"]["minute"] == end - 1
    assert report["observed_competition_across_listed_markets"] == dict(
        minutes=1440, listed=3, score_known=1, score_unknown=2
    )
    assert "missing_raw_minutes" not in report["book_coverage"]
