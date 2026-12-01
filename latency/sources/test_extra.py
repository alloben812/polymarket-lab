from urllib.error import HTTPError

import pytest
from latency.sources import extra


RULE = """This market will resolve according to the number of times Elon Musk (@elonmusk), posts on X from November 24 12:00 PM ET to December 1, 2026 12:00 PM ET.
Deleted posts will count as long as they remain available long enough to be captured by the tracker (~5 minutes).
The resolution source for this market is the 'Post Counter' figure for posts found at https://xtracker.polymarket.com."""
EVENT = "elon-musk-of-tweets-november-24-december-1-2026"
UID = "abcd1234-1234-4321-aaaa-123456abcdef"


def binding(q="0-19"):
    base = {
        "tokens": {"Yes": "001", "No": "002"},
        "rules": RULE,
        "end_ms": extra.utc_ms("2026-12-01T17:00:00Z"),
        "question": f"Will Elon Musk post {q} tweets from November 24 to December 1, 2026?",
        "event": EVENT,
        "condition_id": "one",
    }
    return extra.bind({"slug": EVENT}, {}, base)


def source(total=19, complete=False):
    return {
        "success": True,
        "data": {
            "id": UID,
            "marketLink": "https://polymarket.com/event/" + EVENT,
            "startDate": "2026-11-24T17:00:00.000Z",
            "endDate": "2026-12-01T16:59:59.000Z",
            "user": {"platform": "X", "handle": "elonmusk"},
            "stats": {"total": total, "isComplete": complete},
            "isActive": not complete,
        },
    }


def test_verified_crossing_without_inventing_source_timestamp():
    m = dict(binding(), period_id=UID)
    assert m["kind"] == "xtracker" and m["independent"] is False
    prev, done = {}, set()
    t = m["count_start_ms"] + 1000
    assert extra.x_facts(source(18), [m], t, prev, done) == []
    result = extra.x_facts(source(20), [m], t + 100, prev, done)
    assert result[0]["token"] == "002" and result[0]["source_ms"] is None
    assert result[0]["previous_ms"] == t and result[0]["final"] is False
    assert extra.x_facts(source(22), [m], t + 200, prev, done) == []


def test_correction_and_bad_period_censor():
    m = dict(binding("20+"), period_id=UID)
    prev, done = {}, set()
    t = m["count_start_ms"] + 1000
    extra.x_facts(source(19), [m], t, prev, done)
    missing = source(20)
    missing["data"]["user"]["platform"] = "TRUTH_SOCIAL"
    assert extra.x_facts(missing, [m], t + 200, prev, done) == []
    assert extra.x_facts(source(20), [m], t + 300, prev, done) == []
    extra.x_facts(source(10), [m], t + 400, prev, done)
    assert extra.x_facts(source(21), [m], t + 500, prev, done) == []
    assert extra.x_period([source()["data"], source()["data"]], m) is None


def test_terminal_only_published_after_end():
    m = dict(binding(), period_id=UID)
    prev, done = {}, set()
    t = m["end_ms"]
    assert extra.x_facts(source(15), [m], t - 1000, prev, done) == []
    assert extra.x_facts(source(16), [m], t + 100, prev, done) == []
    terminal = extra.x_facts(source(17, True), [m], t + 300, prev, done)
    assert terminal[0]["outcome"] == "Yes" and terminal[0]["terminal_counter"]


def liga_market():
    home, away = "FC Bayern München", "SC Paderborn 07"
    rules = (
        f"In the upcoming Bundesliga game between {home} and {away}, originally scheduled for Friday. "
        f'If {home} wins, this market will resolve to "Yes". The primary resolution source for this market will be '
        "official match information from Bundesliga (https://www.bundesliga.com/en/bundesliga)."
    )
    return extra.bind(
        {
            "slug": "bun-bay-scp-2026-12-04",
            "title": home + " vs. " + away,
            "startTime": "2026-12-04T19:30:00Z",
        },
        {"sportsMarketType": "moneyline", "groupItemTitle": home},
        {
            "tokens": {"Yes": "Y", "No": "N"},
            "rules": rules,
            "question": "Will Bayern win?",
            "event": "bun-x",
            "condition_id": "cid",
        },
    )


def fixture():
    return {
        "matchID": 83255,
        "leagueShortcut": "bl1",
        "matchDateTimeUTC": "2026-12-04T19:30:00Z",
        "team1": {"teamName": "FC Bayern München"},
        "team2": {"teamName": "SC Paderborn 07"},
        "goals": [],
        "matchIsFinished": False,
    }


def test_same_name_different_fixture_or_duplicates_rejected():
    m = liga_market()
    g = fixture()
    assert extra.fixture([g], m) == g
    assert extra.fixture([g, g], m) is None
    assert extra.fixture([{**g, "leagueShortcut": "bl2"}], m) is None
    assert extra.fixture([{**g, "matchDateTimeUTC": "2026-12-04T19:30:01Z"}], m) is None


def test_liga_scoring_direction_and_exact_final_score():
    m, g = liga_market(), fixture()
    t = m["scheduled_ms"] + 2000
    prev, done = {}, set()
    assert extra.liga_facts([g], [m], t, prev, done) == []
    g["goals"] = [{"scoreTeam1": 1, "scoreTeam2": 0}]
    f = extra.liga_facts([g], [m], t + 1000, prev, done)[0]
    assert f["outcome"] == "Yes" and not f["terminal_score"] and not f["final"]
    g["matchIsFinished"] = True
    g["matchResults"] = [
        {"resultTypeKind": "After90Minutes", "pointsTeam1": 1, "pointsTeam2": 1}
    ]
    f = extra.liga_facts([g], [m], t + 3000, prev, done)[0]
    assert f["terminal_score"] and f["outcome"] == "No" and f["source_ms"] is None


def test_provider_contact_gate_and_persistent_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(extra, "DATA", tmp_path)
    monkeypatch.delenv(extra.CONTACT_ENV, raising=False)
    data = []
    extra.record([liga_market()], data.append, extra.time.time() + 10)
    assert data[0]["reason"] == "no_authorized_public_contact_for_provider_terms"

    def refuse(*args, **kwargs):
        raise HTTPError("https://xtracker.polymarket.com/", 429, "busy", {}, None)

    monkeypatch.setattr(extra, "urlopen", refuse)
    ch = extra.Channel("xtracker", data.append, extra.time.time() + 2, 0, extra.UA)
    with pytest.raises(StopIteration):
        ch.get(extra.X + "/trackings")
    assert ch.halt.read_text() == "429"


def mock_xtracker(tmp_path, monkeypatch, replies, *, seconds=590):
    from io import BytesIO
    from types import SimpleNamespace
    import json

    captured, calls = [], []
    start = binding()["count_start_ms"] / 1000 + 1000
    clock = [start]

    def sleep(delay):
        clock[0] += delay

    monkeypatch.setattr(extra, "DATA", tmp_path)
    monkeypatch.setattr(
        extra,
        "time",
        SimpleNamespace(
            time=lambda: clock[0], sleep=sleep, time_ns=lambda: round(clock[0] * 1e9)
        ),
    )
    monkeypatch.setattr(extra.random, "uniform", lambda a, b: 0)
    steps = iter(replies)

    def fetch(req, timeout):
        calls.append((req.full_url, clock[0]))
        reply = next(steps)
        if isinstance(reply, Exception):
            raise reply
        stream = BytesIO(json.dumps(reply).encode())
        stream.geturl = lambda: req.full_url
        return stream

    monkeypatch.setattr(extra, "urlopen", fetch)
    return captured, calls, start + seconds


def test_xtracker_timeout_retries_once_and_rebases_each_period(tmp_path, monkeypatch):
    from urllib.error import URLError

    a = binding()
    b = dict(a, event="other-period", condition_id="two")
    uid_b = UID.replace("abcd", "bcde")

    def b_response(total):
        data = source(total)
        data["data"].update(
            id=uid_b, marketLink="https://polymarket.com/event/other-period"
        )
        return data

    listing = {"success": True, "data": [source()["data"], b_response(19)["data"]]}
    replies = [
        listing,
        source(18),
        b_response(18),
        URLError(TimeoutError()),
        source(20),
        b_response(20),
        source(31),
        b_response(21),
        TimeoutError(),
    ]
    rows, calls, end = mock_xtracker(tmp_path, monkeypatch, replies)
    third = dict(a, condition_id="new", lo=20, hi=29)
    extra.record([a, b, third], rows.append, end)
    gaps = [r for r in rows if r["t"] == "gap"]
    assert [r["reason"] for r in gaps] == ["URLError", "TimeoutError"]
    assert gaps[0]["network_timeout"] and gaps[0]["recovery"] == "single_retry_if_time"
    assert len(calls) == len(replies) and calls[3][0] == calls[4][0]
    assert min(b[1] - a[1] for a, b in zip(calls, calls[1:])) >= 3
    baselines = [r for r in rows if r.get("baseline_after_gap")]
    assert [(r["event"], r["total"]) for r in baselines] == [
        (a["event"], 20),
        (b["event"], 20),
    ]
    facts = [r["f"] for r in rows if r["t"] == "fact"]
    assert [(f["condition_id"], f["previous_ms"]) for f in facts] == [
        ("new", baselines[0]["ms"])
    ]


def test_xtracker_rebase_preserves_previous_facts_and_counter_corrections():
    done, previous = set(), {}
    first = dict(binding(), period_id=UID)
    second = dict(first, condition_id="second", lo=20, hi=29)
    markets = [first, second]
    t = first["count_start_ms"] + 100

    def count(value, delta, **kw):
        return extra.x_facts(source(value), markets, t + delta, previous, done, **kw)

    assert not count(19, 0)
    assert [r["condition_id"] for r in count(20, 100)] == ["one"]
    assert not count(15, 200, baseline_only=True)
    assert (EVENT, "corrected") in done and "one" in done
    assert not count(28, 300, baseline_only=True)
    assert not count(30, 400)


@pytest.mark.parametrize(
    "failure",
    [
        HTTPError(extra.X, 403, "denied", {}, None),
        HTTPError(extra.X, 429, "busy", {}, None),
        HTTPError(extra.X, 451, "restricted", {}, None),
        HTTPError(extra.X, 503, "unavailable", {}, None),
        extra.URLError("timed out"),
        ValueError("invalid response"),
    ],
)
def test_xtracker_refusal_or_ambiguous_error_has_no_retry(
    tmp_path, monkeypatch, failure
):
    rows, calls, end = mock_xtracker(tmp_path, monkeypatch, [failure])
    extra.record([binding()], rows.append, end)
    assert len(calls) == 1
    if isinstance(failure, HTTPError) and failure.code in (403, 429, 451):
        assert rows[-1]["t"] == "refused" and rows[-1]["code"] == failure.code
        extra.record([binding()], rows.append, end)
        assert len(calls) == 1 and rows[-1]["reason"] == "prior_refusal"
    else:
        assert rows[-1]["t"] == "gap" and rows[-1]["reason"] == type(failure).__name__


def test_xtracker_retry_cannot_start_near_segment_deadline(tmp_path, monkeypatch):
    rows, calls, end = mock_xtracker(tmp_path, monkeypatch, [TimeoutError()], seconds=9)
    extra.record([binding()], rows.append, end)
    assert len(calls) == 1 and [r["t"] for r in rows] == ["gap"]
