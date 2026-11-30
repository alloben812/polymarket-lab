import json
from urllib.parse import parse_qs, urlparse
import pytest
from latency.forward_paper.universe import classify, event_pages, market_row


def market():
    return dict(
        slug="any-market",
        conditionId="c",
        active=True,
        endDate="2026-12-01T17:00:00Z",
        question="Will she say “economy”?",
        outcomes='["Yes","No"]',
        clobTokenIds='["123","234"]',
        feesEnabled=True,
        orderMinSize=5,
        feeSchedule={"exponent": 1, "takerOnly": True, "rate": "0.01"},
        description="official rules",
    )


def event(slug="ceo-interview", tags=("mention-markets",)):
    return dict(
        id="345",
        slug=slug,
        createdAt="2026-11-27T16:00:00Z",
        startTime="2026-11-30T17:00:00Z",
        tags=[{"slug": s} for s in tags],
    )


def test_mentions_require_clean_metadata_and_preserve_rule_violations_for_reporting():
    m = market()
    e = event()
    assert market_row(2, e, m)["eligible"]
    assert market_row(2, event("ceo-headlines"), m) is None
    assert market_row(2, event("earnings-call-in-november"), m)["eligible"]
    assert (
        market_row(2, e, dict(m, question='Will she say "economy" 3+ times?')) is None
    )
    assert market_row(2, e, dict(m, secondsDelay=0))["eligible"] is False
    assert market_row(2, e, dict(m, clobTokenIds=json.dumps(["1", "1"]))) is None
    assert (
        market_row(
            2, e, dict(m, outcomes='["Yes","No","Yes"]', clobTokenIds='["1","2","3"]')
        )
        is None
    )
    assert market_row(2, dict(e, createdAt=e["startTime"]), m) is None


def test_daily_updown_uses_duration_and_market_definition_even_with_unrelated_slug():
    e = event("publisher-renamed-the-event", ("crypto", "up-or-down"))
    e["title"] = "Ethereum Up or Down - November 30"
    m = dict(market(), outcomes='["Up","Down"]')
    row = market_row(3, e, m)
    assert row["asset"] == "ETH" and row["cluster"] == "ETH 2026-12-01"
    assert market_row(3, dict(e, startTime="2026-12-01T13:00:00Z"), m) is None
    with pytest.raises(ValueError, match="unidentified asset"):
        classify(3, dict(e, title="Renamed headline"), m)


def test_pagination_and_repeated_cursor_fail_closed():
    responses = iter([{"events": [1], "next_cursor": "after"}, {"events": [2]}])
    urls = []

    def fetch(url):
        urls.append(parse_qs(urlparse(url).query))
        return next(responses)

    assert list(event_pages("daily", {}, fetch)) == [[1], [2]]
    assert urls[-1]["after_cursor"] == ["after"]
    with pytest.raises(ValueError, match="repeating"):
        list(event_pages("daily", {}, lambda _: {"events": [], "next_cursor": "a"}))
