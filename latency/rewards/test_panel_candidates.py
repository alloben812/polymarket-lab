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
    assert res["summary"] == dict(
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
