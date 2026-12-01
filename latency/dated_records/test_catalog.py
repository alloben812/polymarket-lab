"""Synthetic discovery, side bindings, provenance, transport refusals, and missing markets."""

import json
from unittest.mock import Mock
import pytest

from . import catalog as c
from . import catalog_net as net

CID = "0x" + "8" * 64
M = dict(
    id="42",
    conditionId=CID,
    slug="one",
    question="A?",
    groupItemTitle="A",
    clobTokenIds='["678","456"]',
    outcomes='["No","Yes"]',
    outcomePrices='["1","0"]',
    closed=False,
    active=False,
    acceptingOrders=True,
    enableOrderBook=True,
    description="Rule",
)
E = dict(
    id="77",
    slug="annual",
    title="Top Spotify Artist 2026",
    description="Spotify releases an annual report of artists for 2026.",
    active=True,
    closed=False,
    tags=["spotify"],
    markets=[M],
)


def page(items, at=1000):
    return dict(
        request="/events/77", received_ms=at, response_sha256="synthetic", events=items
    )


def test_side_binding_open_closed_dormant_and_missing():
    open_ = c.build([page([E])], None, {})
    (m,) = open_["markets"]
    assert m["tokens"] == ["456", "678"] and m["outcomes"] == ["Yes", "No"]
    assert m["active"] and m["recordable"] and m["closed_winner"] is None
    dormant = c.market(E, dict(M, acceptingOrders=False), "spotify_wrapped", 1)
    assert not dormant["active"] and dormant["recordable"]
    closed = c.build([page([dict(E, markets=[dict(M, closed=True)])], 2000)], open_, {})
    (m,) = closed["markets"]
    assert (
        m["closed_winner"] == "No" and not m["recordable"] and m["observed_ms"] == 2000
    )
    retained = c.build([page([], 3000)], closed, {})["markets"][0]
    assert retained["missing_from_latest_scan"] and retained["observed_ms"] == 2000
    assert not retained["recordable"]
    with pytest.raises(ValueError, match="mapping"):
        c.build(
            [page([dict(E, markets=[dict(M, clobTokenIds='["23","456"]')])])], open_, {}
        )


@pytest.mark.parametrize(
    "title,rule,result",
    [
        (
            "Precipitation in Seattle in November?",
            "Total precipitation in inches in November, 2026.",
            "precip_seattle",
        ),
        (
            "Precipitation in Seattle November 7 to 12?",
            "Total in November, 2026.",
            None,
        ),
        (
            "#1 Searched Actor on Google this year?",
            "Google’s official Year in Search list for 2025.\nFallback is January 2026.",
            None,
        ),
        (
            "#1 Searched Actor on Google 2026?",
            "Google’s official Year in Search Global list for 2026.",
            "year_in_search",
        ),
        (
            "Top US Artist 2026",
            "Spotify releases an annual report of the top artists.",
            "spotify_wrapped",
        ),
        (
            "#1 Spotify song this week?",
            "Spotify Wrapped and annual results for 2026 may affect this chart.",
            None,
        ),
        (
            "TIME Person of the Year 2026: Which theme?",
            "TIME Person of the Year 2026.",
            "time_poy",
        ),
        (
            "Financial Times Person of the Year 2026",
            "Financial Times Person of the Year 2026.",
            None,
        ),
    ],
)
def test_family(title, rule, result):
    assert c.family(dict(E, title=title, description=rule)) == result


def test_union_without_losing_returned_legs_and_invalid_pair():
    new = dict(M, id="88", conditionId="0x" + "7" * 64, clobTokenIds="[]")
    d = c.build([page([E]), page([dict(E, markets=[new])], 1001)], None, {})
    assert len(d["markets"]) == 2 and d["events"][0]["market_count"] == 2
    bad = next(m for m in d["markets"] if m["market_id"] == "88")
    assert not bad["side_binding_valid"] and not bad["recordable"]
    closed = c.build([page([dict(E, closed=True, markets=[new])], 1002)], d, {})
    assert all(not m["recordable"] for m in closed["markets"])


def test_pagination_requires_unique_progress_and_both_public_pages():
    client = Mock()
    client.page.side_effect = [
        dict(page([E]), next_cursor="a"),
        dict(page([]), next_cursor=None),
    ]
    assert len(list(c.tag_pages(client, "spotify", "false"))) == 2
    assert client.page.call_args.args[1]["after_cursor"] == "a"
    client.page.side_effect = [
        dict(page([E]), pagination={"hasMore": True}),
        dict(page([E]), pagination={"hasMore": False}),
    ]
    with pytest.raises(net.Deferred, match="repeated"):
        list(c.search_pages(client, "one"))


@pytest.mark.parametrize("status", [302, 403, 429])
def test_redirect_not_followed_permanent_403_and_persisted_429(
    tmp_path, monkeypatch, status
):
    client = net.Gamma(tmp_path)
    client.next_disk_check = float("inf")
    response = Mock(status=status, headers={})
    conn = Mock()
    conn.getresponse.return_value = response
    wire = Mock(return_value=conn)
    monkeypatch.setattr(net, "HTTPSConnection", wire)
    monkeypatch.setattr(net, "exclusion_until", lambda *args, **kw: 0)
    with pytest.raises(net.Deferred, match=str(status)):
        client.page("/events/123", {})
    assert wire.call_count == 1
    if status in (403, 429):
        again = net.Gamma(tmp_path)
        with pytest.raises(net.Deferred, match=str(status)):
            again.page("/different", {})
        assert wire.call_count == 1
        policy = json.loads((tmp_path / "gamma-policy.json").read_bytes())
        assert (
            policy.get("refused")
            if status == 403
            else policy["until"] >= policy["last"] + 90
        )


def test_macro_guard_before_any_network(tmp_path, monkeypatch):
    client = net.Gamma(tmp_path)
    client.next_disk_check = float("inf")
    monkeypatch.setattr(net, "exclusion_until", lambda *a, **k: 123)

    def forbidden(*a, **k):
        raise AssertionError("no request inside release window")

    monkeypatch.setattr(net, "HTTPSConnection", forbidden)
    with pytest.raises(net.Deferred, match="protected_macro"):
        client.page("/events/123", {})


def test_two_conditions_cannot_claim_the_same_token():
    extra = dict(M, id="89", conditionId="0x" + "3" * 64)
    with pytest.raises(ValueError, match="same CLOB token"):
        c.build([page([dict(E, markets=[M, extra])])], None, {})
