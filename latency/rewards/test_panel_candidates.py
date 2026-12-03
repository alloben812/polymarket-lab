import json

import pytest

from .panel_candidates import MINUTE, build_candidates, utc
from .quoter_store import database, pack
from .test_quoter_selection import data, fixture, save


T = 29934660


def shell(root):
    for key in ("slots", "minutes", "quoter"):
        (root / key).mkdir()
    return root


def seal(root, t, n=24):
    fixtures = [fixture(f"cid-{i:02d}", rate=20 + i, size=100) for i in range(n)]
    x = data(*fixtures, tick=t)
    for row in x[4]["markets"]:
        row["question"] = "Real title " + row["conditionId"]
    # One observed one-sided book must not count as empty.
    x[3]["books"].pop()
    x[-1]["books_complete"] = False
    path = save(root, x)
    path.rename(root / "minutes" / f"{t}.jsonl.zst")
    (root / "slots" / f"{t}.json").write_text(
        json.dumps({"minute": t, "finished_ms": x[-1]["finished_ms"]})
    )


def db_roster(root):
    q = root / "quoter"
    start = T - 60
    (q / "campaign.json").write_text(json.dumps({"start_minute": start}))
    db = database(q / "paper.sqlite")

    def decision(t, rank, cids):
        payload = dict(
            ranked_minute=rank,
            roster=cids,
            rows=[{"cid": c, "eligible": True} for c in cids],
        )
        db.execute(
            "INSERT INTO decisions VALUES(?,?,?,?)",
            (t, t * MINUTE - 300, "sealed", pack(payload)),
        )

    decision(start, start, ["cid-01"])
    decision(T - 1, start, ["cid-01"])
    decision(T, T, ["cid-01", "cid-21", "cid-23"])
    decision(T + 1, T, ["cid-01", "cid-21", "cid-23"])
    decision(T + 2, T + 2, ["future"])
    records = [
        dict(
            kind="quote",
            model="P",
            cid="cid-01",
            ts_ms=T * MINUTE,
            prices=[0.48, 0.47],
            live=[True, False],
            size=100,
        ),
        dict(
            kind="sample",
            model="P",
            cid="cid-01",
            ts_ms=T * MINUTE + 30000,
            book_ms=T * MINUTE + 28988,
            status="known",
            competitor=2,
            share=0.25,
            rate=21,
            reward_usd=21 * 0.25 / 1440,
        ),
    ]
    db.execute(
        "INSERT INTO accounted VALUES (?,?,?)",
        (T, pack(records), pack({"print_sealed_ms": (T + 1) * MINUTE})),
    )
    db.commit()
    db.close()


def test_rank_summary_roster_entry_and_paper_quotes_have_independent_timestamps(
    tmp_path,
):
    root = shell(tmp_path)
    seal(root, T)
    db_roster(root)
    res = build_candidates(root, now_ms=(T + 1) * MINUTE + 500)
    assert res["snapshot_state"] == "observed" and res["snapshot_minute_utc"] == utc(
        T * MINUTE
    )
    assert res["listed_markets"] == 24 and res["rankable_markets"] == 23
    assert not res["books_complete"] and res["listing_complete"]
    winners = res["top20"]
    assert len(winners) == 20 and [r["rank"] for r in winners] == list(range(1, 21))
    assert (
        winners[0]["condition_id"] == "cid-22"
        and winners[0]["question"] == "Real title cid-22"
    )
    assert (
        winners[0]["estimated_daily_reward_usd"] == 42
        and winners[0]["collateral_usd"] == 95
    )
    assert (
        winners[0]["reward_per_collateral"] == pytest.approx(42 / 95)
        and not winners[0]["meets_basket_filters"]
    )
    assert {
        k: res["summary"][k]
        for k in (
            "rate_ge_20",
            "known_scores",
            "unknown_scores",
            "zero_markets",
            "zero_pool_usd_day",
            "lt10_markets",
            "lt10_pool_usd_day",
        )
    } == dict(
        rate_ge_20=24,
        known_scores=23,
        unknown_scores=1,
        zero_markets=23,
        zero_pool_usd_day=sum(range(20, 43)),
        lt10_markets=23,
        lt10_pool_usd_day=sum(range(20, 43)),
    )
    b = res["basket"]
    assert b["state"] == "current" and b["decision_utc"] == utc((T + 1) * MINUTE)
    assert b["last_accounted_utc"] == utc(T * MINUTE)
    carried, added, unpriced = b["rows"]
    assert carried["entered_basket_utc"] == utc((T - 60) * MINUTE) and added[
        "entered_basket_utc"
    ] == utc(T * MINUTE)
    assert (
        unpriced["entered_basket_utc"] == utc(T * MINUTE)
        and unpriced["condition_id"] == "cid-23"
    )
    assert unpriced["quote_share"] is unpriced["empty_band"] is None
    most = carried["models_last_accounted_minute"]
    assert (
        most["P"]["quote"]["no_bid"] is None
        and most["P"]["sample"]["estimated_daily_reward_usd"] == 5.25
    )
    assert most["O"] == dict(placed=False, quote=None, sample=None)
    assert json.loads(json.dumps(res, allow_nan=False)) == res


def test_unknown_stale_and_unavailable_data_never_become_zero(tmp_path):
    root = shell(tmp_path)
    x = build_candidates(root, (T + 1) * MINUTE)
    assert x["snapshot_state"] == "missing" and x["basket"]["state"] == "unavailable"
    assert (
        x["as_of_utc"] == utc((T + 1) * MINUTE) and x["summary"]["zero_markets"] is None
    )
    seal(root, T)
    db_roster(root)
    stale = (T + 4) * MINUTE
    (root / "status.json").write_text(
        json.dumps({"last": {"minute": T, "finished_ms": T * MINUTE + 55000}})
    )
    x = build_candidates(root, stale)
    assert x["snapshot_state"] == "stale_or_previous_day" and not x["top20"]
    assert x["summary"]["zero_pool_usd_day"] is None
    assert x["basket"]["state"] == "last_known" and x["snapshot_minute_utc"] == utc(
        T * MINUTE
    )
    (root / "minutes" / f"{T}.jsonl.zst").write_bytes(b"invalid snapshot")
    x = build_candidates(root, (T + 1) * MINUTE)
    assert (
        x["snapshot_state"] == "invalid_or_unavailable"
        and x["summary"]["known_scores"] is None
    )


def test_disk_pause_preserves_last_sealed_continuation_timestamp(tmp_path):
    root = shell(tmp_path)
    seal(root, T)
    seal(root, T + 2)
    seal(root, T + 20)
    now = (T + 10) * MINUTE
    (root / "status.json").write_text(
        json.dumps({"last": {"minute": T, "finished_ms": T * MINUTE + 55000}})
    )
    (root / "quoter/capture-status.json").write_text(
        json.dumps({"last": {"minute": T + 9, "reason": "disk_guard"}})
    )
    receipt = json.loads((root / "slots" / f"{T + 2}.json").read_bytes())
    (root / "minutes" / f"{T + 3}.jsonl.zst").touch()
    (root / "slots" / f"{T + 3}.json").write_text(
        json.dumps(dict(minute=T + 3, finished_ms=now + 1))
    )
    (root / "minutes" / f"{T + 4}.jsonl.zst.open").touch()
    result = build_candidates(root, now)
    assert result["snapshot_state"] == "stale_or_previous_day"
    assert result["snapshot_minute_utc"] == utc((T + 2) * MINUTE)
    assert result["snapshot_completed_utc"] == utc(receipt["finished_ms"])
    assert result["top20"] == [] and result["rankable_markets"] is None
    assert result["summary"]["zero_pool_usd_day"] is None


def test_zero_pool_filters_and_date_are_independent_of_reported_activity(tmp_path):
    from .panel_candidates import market_state, rank_and_summary, display_row

    at = T * MINUTE
    row = dict(
        rate=80,
        active=True,
        eligible=True,
        end_ms=at + 2 * 86400000,
        book_first_ms=at - 200,
        book_ms=at - 100,
        observed_competitor=0.0,
        pair_inside=True,
        own=2.5,
        share=1.0,
        rank_score=4.0,
        collateral=20.0,
    )
    cases = {
        "open": row,
        "small_rate": {**row, "eligible": False, "rate": 25},
        "just_ended": {**row, "end_ms": at},
        "unknown_end": {**row, "end_ms": None},
        "unknown_end_inactive": {**row, "active": False, "end_ms": None},
        "unknown_activity": {**row, "active": None},
        "closed": {**row, "active": False},
        "unknown_score": {**row, "observed_competitor": None},
    }
    ranked, s = rank_and_summary(cases, at + 100, True, at)
    assert len(ranked) == 8 and (s["zero_markets"], s["zero_pool_usd_day"]) == (7, 505)
    assert (s["zero_open_markets"], s["zero_open_pool_usd_day"]) == (2, 105)
    assert (
        s["zero_open_basket_eligible_markets"],
        s["zero_open_basket_eligible_pool_usd_day"],
    ) == (1, 80)
    assert (s["zero_unknown_end_markets"], s["zero_unknown_end_pool_usd_day"]) == (
        2,
        160,
    )
    assert (
        s["zero_unknown_activity_markets"]
        == s["zero_inactive_markets"]
        == s["zero_end_reached_markets"]
        == 1
    )
    assert market_state(cases["just_ended"], at - 1) == "open"
    gone = display_row("yes", cases["just_ended"], at + 100, {}, at)
    assert (
        gone["reported_activity_flags"] is True
        and gone["current_market_active"] is False
    )
    assert (
        display_row("missing", cases["unknown_end"], at + 100, {}, at)[
            "current_market_active"
        ]
        is None
    )
    assert (
        rank_and_summary({"missing": cases["unknown_score"]}, at, False, at)[1][
            "zero_open_markets"
        ]
        is None
    )


def test_open_ranking_keeps_distinct_unfiltered_ranks_and_uses_seal(tmp_path):
    root = shell(tmp_path)
    at = T * MINUTE
    rows = data(
        fixture("expired", rate=130, end=utc(at + 55000)),
        fixture("unknown", rate=110, end=None),
        fixture("between_seal_and_generation", rate=90, end=utc(at + 58000)),
        tick=T,
    )
    raw = save(root, rows)
    raw.rename(root / "minutes" / f"{T}.jsonl.zst")
    (root / "slots" / f"{T}.json").write_text(
        json.dumps({"minute": T, "finished_ms": at + 55000})
    )
    doc = build_candidates(root, at + 61000)
    assert [r["condition_id"] for r in doc["top20"]] == [
        "expired",
        "unknown",
        "between_seal_and_generation",
    ]
    assert [r["condition_id"] for r in doc["top20_open"]] == [
        "between_seal_and_generation"
    ]
    assert [r["current_market_active"] for r in doc["top20"]] == [False, None, True]
    assert [r["reported_activity_flags"] for r in doc["top20"]] == [True] * 3
    assert doc["summary"]["zero_open_basket_eligible_markets"] == 0
