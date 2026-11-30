from datetime import UTC, datetime, timedelta
from hashlib import sha256
import gzip
import json

import pytest

from latency.lead3_archive import report as reports
from latency.lead3_archive.catalog import FIRST, TAGS, database
from latency.lead3_archive.prefix import Evidence, certify, cutoff, hour_label
from latency.lead3_archive.scoring import DAY, END, START, summarize
from latency.lead3_archive.test_scoring import fill

H = 3_600_000
S = "1" * 64
SOURCE = dict(
    archive_revision=reports.ARCHIVE_REVISION,
    runtime_sha256=S,
    protocol=S,
    fair=S,
    stats=S,
)
BOUNDS = {
    "start_ms": START + 6 * H,
    "end_ms": END - 18 * H,
    "listings": [
        dict(day="2026-08-18", hours=list(range(6, 24)), listing_sha256=S),
        dict(day="2026-11-30", hours=list(range(6)), listing_sha256=S),
    ],
}
BASE = START + 12 * H


def market_item(i, td, won=False, gate=True):
    row = fill(i, won=won)
    cid = row["condition_id"]
    row.update(t_d=td, end_ms=td + H, bbo_match=gate)
    m = dict(
        condition_id=cid,
        slug=cid,
        asset=row["asset"],
        end_ms=td + H,
        close_ms=td + H + 3000,
        tokens=["Y", "N"],
        outcomes=["Up", "Down"],
        winner="Up" if won else "Down",
        min_size="5",
        cluster=f"{row['asset']} {datetime.fromtimestamp((td + H) / 1000, UTC).date()}",
        market_type="above",
    )
    grid = {
        "rows": [row],
        "bbo": {"matched" if gate else "mismatch": 1},
        "unmeasured": 0,
    }
    return dict(
        market=m,
        canonical="Y",
        rows_read=3,
        missing_hours=[],
        opening_evidence={},
        grids=[grid],
    )


def gamma(db, day, items):
    with db:
        db.execute("insert into days values(?,1)", (str(day),))
        for tag in TAGS:
            for closed in (0, 1):
                db.execute(
                    "insert into pages values(?,?,?,?,?,?,?,?)",
                    (str(day), tag, closed, "", "", 0, 0, S),
                )
        for item in items:
            m = item["market"]
            db.execute(
                "insert into markets values(?,?,?)",
                (m["condition_id"], m["end_ms"], json.dumps(m)),
            )


def info(hour):
    return dict(
        hour=hour,
        generation="gen",
        files=["crypto.parquet"],
        manifest_sha256=S,
        canonical_sha256=S,
        opening_sha256=S,
    )


def receipt(tmp, day, items):
    tape = tmp / f"{day}.jsonl.gz"
    with gzip.open(tape, "wt") as f:
        for item in items:
            f.write(json.dumps(item) + "\n")
    hrs = set()
    for item in items:
        td = item["market"]["end_ms"] - H
        hrs.update(hour_label(t) for t in range((td // H - 1) * H, td + H + H, H))
    return dict(
        day=str(day),
        markets=len(items),
        sealed_hours=[info(h) for h in sorted(hrs)],
        unavailable_hours=[],
        source=SOURCE,
        published_bounds=BOUNDS,
        decision_file=tape.name,
        decision_sha256=sha256(tape.read_bytes()).hexdigest(),
        excluded=[],
        unresolved=[],
        no_canonical=[],
        opening_evidence={},
        grids=[dict(unmeasured=0, bbo={})],
    )


def sample(items):
    rows = [r for item in items for r in reports.entries(item, 0)]
    return summarize(
        rows,
        coverage_complete=False,
        bbo_matched=0,
        bbo_checked=0,
        as_of_ms=START + 3 * DAY,
    )


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "DATA", tmp_path)
    db = database(tmp_path / "gamma.sqlite")
    items = [market_item(i, BASE) for i in range(5)]
    # A mismatch tied with the four losses, but ordered after the stop.
    items[-1]["grids"][0]["rows"][0]["bbo_match"] = False
    items[-1]["grids"][0]["bbo"] = {"mismatch": 1}
    (tmp_path / "days").mkdir()
    docs = []
    for delta, group in enumerate([items, [], []]):
        day = FIRST + timedelta(days=delta)
        gamma(db, day, group)
        docs.append(receipt(tmp_path / "days", day, group))
    return db, items, docs


def proof(inputs, *, result=None, bounds=BOUNDS):
    db, items, docs = inputs
    return certify(
        result or sample(items),
        docs,
        bounds,
        db,
        0,
        reports.checkpoint_source,
        reports.read_items,
        reports.entries,
    )


def test_fourth_loser_tie_excludes_later_trigger_and_later_gap(inputs):
    db, items, docs = inputs
    docs[-1].update(source={"archive_revision": "future"})
    p = proof(inputs)
    assert p["coverage_proven"] and p["bbo_checked"] == p["bbo_matched"] == 4
    assert (
        p["cutoff"]["condition_id"] == "m0003"
        and p["filled_markets_closed_after_cutoff"] == 4
    )
    assert p["required_days"] == p["sealed_days"] == 2


def test_next_day_and_gamma_cursor_are_required(inputs):
    db, _, docs = inputs
    docs.pop(1)
    db.execute("delete from pages where day=? and tag=?", (str(FIRST), "daily"))
    p = proof(inputs)
    assert not p["coverage_proven"]
    assert (
        p["reasons"]["unsealed_day"] == 1
        and p["reasons"]["incomplete_gamma_cursor_chain"] == 2
    )


def test_market_missing_from_receipt_and_unlocated_parse_rejection_block(inputs):
    db, _, _ = inputs
    extra = market_item(54, BASE - 5000)["market"]
    db.execute(
        "insert into markets values(?,?,?)",
        (extra["condition_id"], extra["end_ms"], json.dumps(extra)),
    )
    db.execute("insert into rejected values('unknown','parse')")
    p = proof(inputs)
    assert p["reasons"]["gamma_market_absent_from_receipt"] == 1
    assert p["reasons"]["unlocated_or_early_catalog_rejection"] == 1


def test_missing_hour_calibration_and_unknown_settlement_block(tmp_path, inputs):
    db, items, docs = inputs
    r = items[0]["grids"][0]["rows"][0]
    r["won"] = None
    del r["bbo_match"]
    items[0]["missing_hours"] = [hour_label(BASE - 1)]
    docs[0] = receipt(tmp_path / "days", FIRST, items)
    p = proof(
        inputs, result=dict(ordered_stop_ms=BASE, losing_tickets=[{"market": "m0003"}])
    )
    assert not p["coverage_proven"]
    for reason in [
        "missing_archive_hour",
        "unresolved_or_unmapped_fill",
        "missing_trigger_calibration_evidence",
    ]:
        assert p["reasons"][reason] >= 1


def test_missing_polls_and_undated_opening_conflicts_block(tmp_path, inputs):
    db, items, docs = inputs
    items[0]["opening_evidence"] = {"conflict": 1}
    items[0]["grids"][0]["rows"][0]["t_d"] -= 5000
    docs[0] = receipt(tmp_path / "days", FIRST, items)
    p = proof(inputs)
    assert "poll_hole_or_after_terminal" in p["reasons"]
    assert "unlocated_opening_conflict_or_evidence_missing" in p["reasons"]


def test_volume_key_and_calendar_only_boundary():
    assert cutoff(
        dict(
            ordered_stop_ms=None,
            volume_met=True,
            sample_end_ms=BASE,
            sample_cutoff_market="m0269",
        )
    ) == (BASE, "m0269")
    assert cutoff(
        dict(
            ordered_stop_ms=None,
            volume_met=True,
            sample_end_ms=BASE,
            sample_cutoff_market="",
        )
    ) == (BASE, "")
    ev = Evidence((BASE, ""), 0, BOUNDS)
    assert not ev.relevant(market_item(7, BASE)["market"])
    assert ev.relevant(market_item(7, BASE - 5000)["market"])


def test_only_locatable_hidden_trigger_can_enter_bbo_denominator():
    ev = Evidence((BASE, "z"), 0, BOUNDS)
    ev.hidden_triggers(
        {
            "bbo": {"matched": 2},
            "rows": [
                [BASE, "unmeasured", 2],
                {"t_d": BASE - 5000, "status": "filled", "bbo_match": True},
            ],
        },
        "a",
    )
    assert (
        ev.hidden_triggers_unlocalised == 1
        and ev.failures["unlocated_unmeasured_triggers"] == 1
    )
    ev = Evidence((BASE, "z"), 0, BOUNDS)
    ev.hidden_triggers({"bbo": {"missing": 1}, "rows": [[BASE, "unmeasured", 1]]}, "a")
    assert ev.bbo["missing"] == 1 and ev.hidden_triggers_in_prefix == 1


def test_unconfirmed_is_checked_and_mismatches_count_only_until_cutoff(
    tmp_path, inputs
):
    db, items, docs = inputs
    row = items[0]["grids"][0]["rows"][0]
    row["bbo_match"] = None
    items[0]["grids"][0]["bbo"] = {"missing": 1}
    docs[0] = receipt(tmp_path / "days", FIRST, items)
    p = proof(inputs)
    assert p["coverage_proven"] and p["bbo_checked"] == 4 and p["bbo_matched"] == 3
    assert p["bbo"]["missing"] == 1


def test_missing_bounds_or_mixed_prefix_sources_cannot_pass(inputs):
    assert not proof(inputs, bounds=None)["coverage_proven"]
    inputs[2][1]["source"] = {**SOURCE, "runtime_sha256": "2" * 64}
    assert "missing_or_mixed_checkpoint_sources" in proof(inputs)["reasons"]


def publish_fixture(tmp_path, monkeypatch, db, docs):
    monkeypatch.setattr(reports, "database", lambda: db)
    (tmp_path / "archive-boundaries.json").write_text(json.dumps(BOUNDS))
    for doc in docs:
        (tmp_path / "days" / (doc["day"] + ".json")).write_text(json.dumps(doc))


def test_report_certifies_four_losses_despite_unpublished_late_hours(
    tmp_path, inputs, monkeypatch
):
    db, items, docs = inputs
    publish_fixture(tmp_path, monkeypatch, db, docs)
    result = reports.report()
    assert result["verdict"] == "ARCHIVE-FAIL" and result["coverage_complete"]
    assert not result["full_period_coverage_complete"]
    assert (
        result["bbo_checked"] == 4
        and result["prefix_certificate"]["cutoff"]["condition_id"] == "m0003"
    )
    db.execute("delete from days where day=?", (str(FIRST + timedelta(days=1)),))
    assert reports.report()["verdict"] == "INCONCLUSIVE"


def test_volume_pass_uses_270th_ticket_and_following_closed_day(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "DATA", tmp_path)
    (tmp_path / "days").mkdir()
    db = database(tmp_path / "gamma.sqlite")
    docs = []
    for d in range(46):
        group = (
            [market_item(i, BASE + d * DAY, won=True) for i in range(6 * d, 6 * d + 6)]
            if d < 45
            else []
        )
        day = FIRST + timedelta(days=d)
        gamma(db, day, group)
        docs.append(receipt(tmp_path / "days", day, group))
    publish_fixture(tmp_path, monkeypatch, db, docs)
    result = reports.report()
    assert result["verdict"] == "ARCHIVE-PASS" and result["sample"]["filled"] == 270
    assert result["prefix_certificate"]["cutoff"] == dict(
        t_d=BASE + 44 * DAY, condition_id="m0269"
    )
    assert result["bbo_checked"] == 270
    assert result["prefix_certificate"]["following_gamma_day"] == str(
        FIRST + timedelta(days=45)
    )
    (tmp_path / "days" / (str(FIRST + timedelta(days=45)) + ".json")).unlink()
    assert reports.report()["verdict"] == "INCONCLUSIVE"
