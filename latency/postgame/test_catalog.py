import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from latency.rewards.capture import Failure
from . import catalog as c

NOW = 1_800_000_000_000
CID = "0x" + "c" * 64
OTHER = "0x" + "d" * 64


def iso(t):
    return datetime.fromtimestamp(t / 1000, UTC).isoformat()


def raw(**updates):
    m = dict(
        conditionId=CID,
        slug="soccer-first-second-draw",
        tags=[{"slug": "sports"}, {"slug": "soccer"}],
        sportsMarketType="moneyline",
        events=[{"id": "10", "slug": "match"}],
        gameStartTime=iso(NOW - 100 * c.MIN),
        startDate=iso(NOW - c.DAY),
        clobTokenIds='["10","11"]',
        outcomes='["Yes","No"]',
        outcomePrices='["0.005","0.995"]',
        orderPriceMinTickSize="0.001",
        orderMinSize=5,
        active=True,
        closed=False,
        acceptingOrders=True,
        enableOrderBook=True,
    )
    return {**m, **updates}


def test_only_precise_game_start_and_full_winner():
    m, why = c.market(raw(), NOW, NOW)
    assert why is None and m["sport"] == "soccer" and m["family"] == "soccer-other-ml"
    assert m["recordable"] and m["eligible"] and m["winner_token"] is None
    assert (
        m["earliest_event_ms"] == NOW + 5 * c.MIN
        and m["watch_from_ms"] == NOW - 10 * c.MIN
    )
    assert (
        c.market(
            raw(
                gameStartTime=None,
                events=[{"id": "10", "slug": "match", "startTime": iso(NOW)}],
            ),
            NOW,
            NOW,
        )[1]
        == "missing_exact_game_start"
    )
    assert (
        c.market(raw(gameStartTime="2027-01-15 12:00"), NOW, NOW)[1]
        == "missing_exact_game_start"
    )
    for kind in ("child_moneyline", "tennis_completed_match", "spreads", None):
        assert c.market(raw(sportsMarketType=kind), NOW, NOW)[0] is None
    assert not c.market(raw(gameStartTime=iso(NOW + 3 * c.MIN)), NOW, NOW)[0][
        "recordable"
    ]
    assert (
        c.market(raw(clobTokenIds="[{}, {}]"), NOW, NOW)[1] == "invalid_binary_identity"
    )


@pytest.mark.parametrize(
    "sport,tags,slug",
    [
        ("soccer", ["sports", "uefa-nations-league"], "match-draw"),
        ("soccer", ["sports", "ucl", "soccer"], "match-a"),
        ("nba", ["sports", "nba"], "nba-a-b"),
        ("nfl", [], "nfl-a-b"),
        ("ncaa-football", ["sports", "cfb"], "cfb-a-b"),
        ("tennis", ["sports", "tennis"], "wta-a-b"),
        ("dota2", ["sports", "esports", "dota-2"], "dota2-a-b"),
        ("cs2", ["sports", "esports", "cs2"], "cs2-a-b"),
    ],
)
def test_sport_rule_and_order(sport, tags, slug):
    m, _ = c.market(
        raw(tags=[{"slug": s} for s in tags], slug=slug, outcomes='["B","A"]'), NOW, NOW
    )
    assert (
        m["sport"] == sport
        and m["tokens"] == ["10", "11"]
        and m["outcomes"] == ["B", "A"]
    )
    assert m["min_game_minutes"] == c.LENGTH[sport]
    assert (
        Decimal(m["tick_size"]) == Decimal(".001") and Decimal(m["min_order_size"]) == 5
    )


def test_keysets_and_expired_watch_closure(tmp_path):
    tracker = raw(
        gameStartTime=iso(NOW - 2 * c.DAY),
        closed=True,
        outcomePrices='["0","1"]',
        closedTime=iso(NOW - 1000),
    )
    (tmp_path / "retain.json").write_text(json.dumps({"condition_ids": [CID]}))

    def fetch(q):
        if "condition_ids" in q:
            assert q["closed"] == "any" and q["condition_ids"] == [CID]
            return {"markets": [tracker]}, NOW
        if q.get("after_cursor"):
            assert q["after_cursor"] == "xyz"
            return {"markets": []}, NOW
        return {"markets": [raw(conditionId=OTHER)], "next_cursor": "xyz"}, NOW

    doc = c.scan(tmp_path, fetch, NOW)
    assert doc["coverage"]["rows"] == 1 and len(doc["coverage"]["pages"]) == 3
    m = next(x for x in doc["markets"] if x["condition_id"] == CID)
    assert m["closed"] and not m["recordable"] and m["closed_ms"] == NOW - 1000
    assert m["winner_token"] == m["winning_asset_id"] == "11" and m["resolved"]
    assert m["observed_ms"] == NOW and doc["coverage"]["missing_followup_ids"] == []


def test_unresolved_and_unavailable_are_not_settlements(tmp_path):
    old = c.market(raw(), NOW, NOW)[0]
    (tmp_path / "catalog.json").write_text(json.dumps({"markets": [old]}))

    def fetch(q):
        if "condition_ids" not in q:
            return {"markets": []}, NOW
        return {"markets": [raw(closed=True, outcomePrices='["0.02","0.98"]')]}, NOW

    d = c.scan(tmp_path, fetch, NOW + 3 * c.DAY)
    m = d["markets"][0]
    assert m["closed"] and not m["resolved"] and m["winner_token"] is None
    d = c.scan(tmp_path, lambda q: ({"markets": []}, NOW), NOW + 3 * c.DAY)
    assert (
        d["coverage"]["missing_followup_ids"] == [CID]
        and not d["markets"][0]["eligible"]
    )
    assert d["markets"][0]["observed_ms"] == NOW and d["markets"][0]["metadata_stale"]


def test_cursor_failure_does_not_replace_prior_catalog(tmp_path, monkeypatch):
    current = json.dumps({"markets": []})
    (tmp_path / "catalog.json").write_text(current)
    monkeypatch.setattr(c, "ROOT", tmp_path)

    class Repeated:
        def __init__(self, root):
            pass

        def page(self, q):
            return {"markets": [raw()], "next_cursor": "clash"}, NOW

    monkeypatch.setattr(c, "PublicGamma", Repeated)
    with pytest.raises(ValueError, match="cursor"):
        c.main()
    assert (tmp_path / "catalog.json").read_text() == current
    assert c.load_json(tmp_path / "catalog-status.json")["state"] == "deferred"


def test_rate_and_host_refusal_survive_restarts(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "DATA", tmp_path)
    monkeypatch.setattr(c, "allocated_bytes", lambda root: 0)
    monkeypatch.setattr(c, "exclusion_until", lambda *a, **kw: None)
    home = tmp_path / "common"
    client = c.PublicGamma(tmp_path, home)

    def reject(*a, **kw):
        raise Failure("gamma", "http_429", 180)

    monkeypatch.setattr(client.client, "request", reject)
    with pytest.raises(Failure):
        client.page({})
    state = c.load_json(home / "gamma-policy.json")
    assert state["until"] > c.time.time() + 170 and state["gap"] >= 4.2
    with pytest.raises(RuntimeError, match="backoff"):
        c.PublicGamma(tmp_path, home).page({})
    c.write_json(home / "gamma-policy.json", {"refused": "http_403"})
    with pytest.raises(RuntimeError, match="refused"):
        c.PublicGamma(tmp_path, home).page({})
