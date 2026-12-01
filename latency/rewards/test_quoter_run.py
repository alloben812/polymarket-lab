import json

from latency.rewards import quoter
from latency.rewards.quoter_account import events_for, verify
from latency.rewards.quoter_engine import initial_state, step, summary
from latency.rewards.quoter_store import coverage, database, pack, period_coverage, put


def test_hourly_decision_keeps_roster_and_drops_missed_deadline(tmp_path, monkeypatch):
    t = 30_120_000
    source = tmp_path / "minutes"
    source.mkdir()
    slots = tmp_path / "slots"
    slots.mkdir()
    for tick in (t, t + 1):
        (source / f"{tick - 1}.jsonl.zst").touch()
        (slots / f"{tick - 1}.json").write_text(
            json.dumps(dict(finished_ms=tick * 60_000 - 2000))
        )

    class Reader:
        cid = "a"

        def read(self, path, prior, boundary):
            row = dict(cid=self.cid, book_ms=boundary - 5000)
            return dict(list_complete=True, markets={self.cid: row}, breadth={})

    r = Reader()
    monkeypatch.setattr(quoter, "read_snapshot", r.read)
    monkeypatch.setattr(
        quoter, "select_portfolio", lambda s: list(s["markets"].values())
    )
    db = database(":memory:")
    first = quoter.decision(db, t, tmp_path, clock=lambda: t * 60_000 - 1000)
    assert first["roster"] == ["a"] and first["rows"][0]["cid"] == "a"
    r.cid = "b"
    next_minute = quoter.decision(
        db, t + 1, tmp_path, clock=lambda: (t + 1) * 60_000 - 1000
    )
    assert next_minute["roster"] == ["a"] and next_minute["rows"] == []
    missed = quoter.decision(db, t + 2, tmp_path, clock=lambda: (t + 2) * 60_000 + 1)
    assert not missed["rows"]
    assert (
        db.execute("SELECT reason FROM decisions WHERE minute=?", (t + 2,)).fetchone()[
            0
        ]
        == "missed_live_deadline"
    )


def test_missing_minute_breaks_spells_without_fabricating_removals():
    db = database(":memory:")

    def slot(tick, markets, complete):
        rows = {
            k: dict(observed_competitor=v, rate=rate)
            for k, (v, rate) in markets.items()
        }
        with db:
            coverage(
                db,
                tick,
                dict(
                    markets=rows,
                    list_complete=complete,
                    breadth={"listed": len(rows)} if rows else {},
                ),
            )

    slot(1, {"m": (0, 60)}, True)
    slot(2, {"m": (0, 70)}, True)
    slot(3, {}, False)
    slot(4, {"m": (0, 80)}, True)
    slot(5, {}, True)
    out = period_coverage(db, 1, 6)
    assert out["changes"] == {
        "rate": {"changes": 1, "markets": 1},
        "removed": {"changes": 1, "markets": 1},
    }
    assert (
        out["spells"]["0"]["observed_spells"] == 2
        and out["spells"]["0"]["max_observed_minutes"] == 2
    )


def test_unobserved_competition_is_not_an_empty_market_count():
    db = database(":memory:")
    for t, (complete, listed, scored, zero) in enumerate(
        [(True, 12, 0, 0), (True, 12, 4, 3), (True, 0, 0, 0), (False, 0, 0, 0)]
    ):
        db.execute(
            "INSERT INTO breadth VALUES (?,?,?)",
            (
                t,
                complete,
                pack(
                    dict(
                        listed=listed,
                        scored=scored,
                        zero=zero,
                        zero_pool_usd_day=20 * zero,
                    )
                ),
            ),
        )
    whole = period_coverage(db, 0, 4)
    assert whole["competition_observed_minutes"] == 2
    assert whole["observations"]["zero"] == dict(
        minutes=2, minimum=0, maximum=3, mean=1.5
    )
    assert whole["observations"]["zero_pool_usd_day"]["mean"] == 30
    assert whole["observations"]["scored"]["minutes"] == 4
    assert "zero" not in period_coverage(db, 0, 1)["observations"]


def test_market_time_and_replay_are_recoverable():
    tick = 1000
    t = tick * 60000
    row = dict(
        cid="m",
        eligible=True,
        size=5,
        rate=50,
        band_cents=5,
        book_ms=t - 2000,
        yes_bid=0.46,
        no_bid=0.46,
    )
    prints = dict(
        counts={"m": 3},
        rewarded_prints=[
            [t // 1000 + 31, "m", "a", "SELL", 0.44, 8],
            [t // 1000 + 1, "m", "a", "SELL", 0.46, 4],
            [t // 1000, "m", "a", "SELL", 0.20, 20],
        ],
    )
    views = [dict(markets={})]
    events, a = events_for(
        tick, dict(rows=[row]), {"m": ["a", "b"]}, {"m"}, views, prints
    )
    assert a["boundary_prints_ignored"] == 1 and not a["unmatched_markets"]
    assert [e["kind"] for e in events] == [
        "mark",
        "refresh",
        "trade",
        "sample",
        "trade",
    ]
    db = database(":memory:")
    state = initial_state(200)
    logs = [r for e in events for r in step(state, e)]
    assert [r["model"] for r in logs if r["kind"] == "fill"] == ["O", "P"]
    with db:
        db.execute(
            "INSERT INTO accounted VALUES (?,?,?)",
            (
                tick,
                pack(logs),
                pack(dict(inputs=events, summary=summary(state, t + 59999))),
            ),
        )
        put(db, "account", state)
    assert verify(db) == dict(verified_minutes=1, state_matches=True)
