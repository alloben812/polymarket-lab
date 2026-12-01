from datetime import UTC, datetime
import json

import pytest
from . import quoter_variants as variants
from .quoter_selection import read_snapshot
from .test_quoter_selection import ASOF, TICK, data, fixture, save


def test_registered_future_hour_and_unchanged_plan(tmp_path):
    start = int(datetime(2026, 12, 1, 0, 0, tzinfo=UTC).timestamp() // 60)
    (tmp_path / "campaign.json").write_text('{"start_minute":123}')
    paths = variants.campaigns(tmp_path)
    assert paths["A"][1] == {"start_minute": 123}
    for variant in ["B", "V"]:
        path, rule = paths[variant]
        assert (
            rule["strategy"] == variant
            and rule["start_minute"] == start
            and rule["budget_per_model"] == 200
        )
        assert path.parent == tmp_path / "variants"
    assert variants.campaigns(tmp_path) == paths
    (paths["B"][0] / "campaign.json").write_text(
        json.dumps({"start_minute": start - 1})
    )
    with pytest.raises(ValueError, match="registration"):
        variants.campaigns(tmp_path)


def test_filters_use_raw_mid_with_inclusive_endpoints_and_observed_temperature_family(
    tmp_path,
):
    temp, sport, missing = fixture("a"), fixture("b"), fixture("c")
    temp[1].update(
        tags=["weather", "daily-temperature"], slug="highest-temperature-in-tokyo"
    )
    sport[1].update(tags=["sports", "soccer"], sportsMarketType="moneyline")
    path = save(tmp_path, data(temp, sport, missing))
    rows = read_snapshot(path, TICK, ASOF, families=True)["markets"]
    assert rows["a"]["family"] == "weather-temperature" and not variants.qualifies(
        rows["a"], "B"
    )
    assert variants.qualifies(rows["b"], "B")
    assert rows["c"]["family"] == "unknown-metadata" and not variants.qualifies(
        rows["c"], "B"
    )
    for value in (0, 0.1, 0.9, 1):
        assert variants.qualifies({"mid": value, "adjusted_mid": 0.5}, "V")
    for value in (None, 0.1005, 0.8995, -1, float("nan")):
        assert not variants.qualifies({"mid": value, "adjusted_mid": 0.01}, "V")
    assert "family" not in read_snapshot(path, TICK, ASOF)["markets"]["a"]


def test_all_three_forward_books_share_wire_and_replay_independently(
    tmp_path, monkeypatch
):
    from . import quoter, quoter_account, quoter_probe, quoter_settlement, quoter_store
    from .test_quoter_selection import book
    import zstandard

    tick = variants.START
    boundary = tick * 60000
    home = tmp_path / "quoter"
    for sub in ["quoter", "minutes", "trades", "slots"]:
        (tmp_path / sub).mkdir()
    (home / "campaign.json").write_text(json.dumps({"start_minute": tick}))
    plans = variants.campaigns(home)
    conns = {
        name: quoter_store.database(dest / "paper.sqlite")
        for name, (dest, _) in plans.items()
    }

    def market(i, slug, tags, bid, ask):
        cid = "0x" + f"{i:064x}"
        c, m, b = fixture(cid, rate=80, size=20, end="2026-12-05T00:00:00Z")
        c["rewards_config"] = [
            {"start_date": "2026-11-30", "end_date": "2026-12-03", "rate_per_day": 80}
        ]
        pair = [str(100 * i), str(100 * i + 1)]
        m.update(slug=slug, tags=tags, tokens=pair)
        return (
            c,
            m,
            [
                book(cid, pair[0], bid, ask),
                book(cid, pair[1], round(1 - ask, 4), round(1 - bid, 4)),
            ],
        )

    markets = [
        market(1, "maximum-temperature", ["weather", "daily-temperature"], 0.42, 0.58),
        market(2, "presidential-election", ["politics"], 0.06, 0.14),
        market(3, "inflation-at-year-end", ["economics"], 0.38, 0.62),
    ]
    temp, extreme, middle = [m["condition_id"] for m, _, _ in markets]
    for minute in (tick - 1, tick):
        raw = data(*markets, tick=minute)
        save(tmp_path, raw).replace(tmp_path / "minutes" / f"{minute}.jsonl.zst")
        (tmp_path / "slots" / f"{minute}.json").write_text(json.dumps(raw[-1]))
    cutoff = boundary - 2000
    observation = quoter.decision_input(tmp_path, tick, cutoff, families=True)
    expected = {"A": {temp, extreme, middle}, "B": {extreme, middle}, "V": {extreme}}
    original = {}
    for name, db in conns.items():
        decision = quoter.decision(
            db, tick, tmp_path, clock=lambda: cutoff, shared=observation, strategy=name
        )
        assert set(decision["roster"]) == expected[name]
        if name != "A":
            assert decision["selection_inputs"][extreme]["mid"] == 0.1
        assert sum(r["collateral"] for r in decision["rows"]) <= 200
        original[name] = db.execute(
            "SELECT payload FROM decisions WHERE minute=?", (tick,)
        ).fetchone()[0]
    assert len(quoter_probe.tokens(quoter_probe.decision(home, tick))) == 6

    prints = dict(
        minute=tick,
        complete=True,
        counts={extreme: 1},
        rewarded_prints=[[boundary // 1000 + 12, extreme, "200", "SELL", 0.01, 20]],
    )
    (tmp_path / "trades" / f"{tick}.json.zst").write_bytes(
        zstandard.ZstdCompressor().compress(json.dumps(prints).encode())
    )
    monkeypatch.setattr(quoter_account, "now_ms", lambda: boundary + 60001)
    assert quoter_account.advance_accounts(tmp_path, conns, plans)
    assert not quoter_account.advance_accounts(tmp_path, conns, plans)
    for name, db in conns.items():
        assert (
            db.execute(
                "SELECT payload FROM decisions WHERE minute=?", (tick,)
            ).fetchone()[0]
            == original[name]
        )
        assert quoter_account.verify(db) == {
            "verified_minutes": 1,
            "state_matches": True,
        }
        records, audit = db.execute("SELECT records,audit FROM accounted").fetchone()
        parsed, summary = (
            quoter_store.unpack(records),
            quoter_store.unpack(audit)["summary"],
        )
        assert {r["cid"] for r in parsed if r["kind"] == "sample"} == expected[name]
        assert all(
            x["fills"] == 1 and x["paper_capital_limit_usd"] == 200
            for x in summary.values()
        )
        assert all(x["locked_usd"] <= 200 for x in summary.values())
        hit = next(r for r in parsed if r["kind"] == "sample" and r["cid"] == extreme)
        if name in ("B", "V"):
            assert (
                hit["yes_in_band"] is False
                and hit["no_in_band"] is True
                and hit["reward_usd"] == 0
            )
            assert extreme in quoter_store.get(db, quoter_settlement.KEY, {})
        else:
            assert "yes_in_band" not in hit
        db.close()
    from .quoter_receipt import minute_receipt

    receipt = minute_receipt(home, tick)
    assert receipt["union"] == 3 and receipt["overlap"] == {
        "A/B": 2,
        "A/V": 1,
        "B/V": 1,
    }
    for name, group in receipt["accounts"].items():
        assert group["state"] == "accounted" and group["roster_count"] == len(
            expected[name]
        )
        assert group["models"]["P"]["placements"] == len(expected[name])
        assert group["models"]["P"]["fills"] == 1 and group["models"]["P"][
            "known_samples"
        ] == len(expected[name])
    assert receipt["probe"] is None
    assert minute_receipt(home, tick + 1)["union"] is None


def test_entire_lot_settlement_tracked_after_merge_and_expired_markouts():
    from .quoter_engine import initial_state
    from .quoter_settlement import needed

    state = initial_state(200)
    state["filled_print_ids"] = {"market": {"minute-print": True}}
    assert not needed(state) and needed(state, track_fills=True) == {"market"}
    state["settlements"]["market"] = {"ts_ms": 1, "payout": 0}
    assert not needed(state, track_fills=True)


def test_late_decision_cannot_open_variant(tmp_path):
    from . import quoter
    from .quoter_store import database

    t = variants.START
    snap = {
        "list_complete": True,
        "markets": {
            "m": {
                "cid": "m",
                "eligible": True,
                "mid": 0.1,
                "family": "sports",
                "rank_score": 1,
                "book_ms": t * 60000 - 5000,
                "collateral": 1,
            }
        },
    }
    db = database(":memory:")
    res = quoter.decision(
        db,
        t,
        tmp_path,
        clock=lambda: t * 60000 + 1,
        shared=(snap, t - 1, "sealed"),
        strategy="V",
    )
    assert res["rows"] == res["roster"] == [] and not res["selection_inputs"]
    assert (
        db.execute("SELECT reason FROM decisions").fetchone()[0]
        == "missed_live_deadline"
    )


def test_variant_seals_after_durable_write_and_rejects_slow_or_changed_intent(tmp_path):
    from . import quoter
    from .quoter_store import database, pack

    t = variants.START
    boundary = t * 60000
    row = dict(
        cid="x",
        mid=0.1,
        eligible=True,
        rank_score=0.1,
        collateral=20,
        book_ms=boundary - 5000,
    )
    snapshot = {"list_complete": True, "markets": {"x": row}}
    db = database(":memory:")
    times = iter([boundary - 500, boundary + 1])
    result = quoter.decision(
        db,
        t,
        tmp_path,
        clock=lambda: next(times),
        shared=(snapshot, t - 1, "sealed"),
        strategy="V",
    )
    assert (
        not result["rows"]
        and not result["roster"]
        and "intent_persisted_ms" not in result
    )
    assert (
        db.execute("SELECT reason FROM decisions").fetchone()[0]
        == "unconfirmed_before_boundary"
    )
    db = database(":memory:")
    times = iter([boundary - 500, boundary - 493])
    result = quoter.decision(
        db,
        t,
        tmp_path,
        clock=lambda: next(times),
        shared=(snapshot, t - 1, "sealed"),
        strategy="V",
    )
    assert (
        result["intent_persisted_ms"] == boundary - 493
        and len(result["intent_sha256"]) == 64
    )
    variants.verify_intents(db)
    with db:
        db.execute("UPDATE decisions SET payload=?", (pack({**result, "roster": []}),))
    with pytest.raises(ValueError, match="acknowledgement"):
        variants.verify_intents(db)
