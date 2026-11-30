import json
from hashlib import sha256

import pytest

from latency.rewards import capture, quoter_engine as engine, quoter_settlement as q
from latency.rewards.quoter_store import database, get, put

CID = "0x" + "c" * 64
OTHER = "0x" + "a" * 64
PAIR = ["12", "34"]
T = 1796083200000


def state(which="held"):
    state = engine.initial_state(200)
    m = engine.market()
    state["accounts"]["P"]["markets"][CID] = m
    if which == "held":
        m.update(qty=[2, 0], cost=[0.8, 0])
    elif which == "unknown":
        m.update(uncertain=True, uncertain_reserve=5)
    elif which == "pending":
        state["accounts"]["P"]["pending"].append({"cid": CID})
    return state


def tokens():
    return [
        {
            "condition_id": CID,
            "resolved": True,
            "outcome": "No",
            "final_price": "0",
            "token_id": "34",
        },
        {
            "condition_id": CID,
            "resolved": True,
            "outcome": "Yes",
            "final_price": "1",
            "token_id": "12",
        },
    ]


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows.pop(),
        lambda rows: rows.append(rows[0]),
        lambda rows: rows[0].update(resolved="false"),
        lambda rows: rows[0].update(resolved=False),
        lambda rows: rows[0].update(token_id="21"),
        lambda rows: rows[1].update(final_price=".999"),
        lambda rows: rows[0].update(final_price=1),
        lambda rows: rows[1].update(outcome="no"),
        lambda rows: rows[0].update(condition_id=OTHER),
    ],
)
def test_requires_exact_binary_proof(mutation):
    rows = tokens()
    mutation(rows)
    assert q.validate(CID, PAIR, rows) is None


def test_receipt_first_observed_and_never_mutated(tmp_path):
    p = q.receipt_path(tmp_path, CID)
    p.parent.mkdir()
    d = dict(
        condition_id=CID,
        tokens=PAIR,
        data=q.validate(CID, PAIR, tokens()),
        yes_payout=1,
        observed_ms=T + 30_000,
    )
    q.seal(p, d)
    raw = p.read_bytes()
    q.seal(p, {**d, "observed_ms": T + 200_000})
    assert p.read_bytes() == raw
    with pytest.raises(ValueError, match="conflicting"):
        q.seal(p, {**d, "yes_payout": 0})
    tick = T // q.MINUTE
    s = state()
    assert not q.sealed_events(tmp_path, s, tick - 1, {CID: PAIR})
    (event,) = q.sealed_events(tmp_path, s, tick, {CID: PAIR})
    assert event["ts_ms"] == T + 30_000
    (later,) = q.sealed_events(tmp_path, s, tick + 2, {CID: PAIR})
    assert later["ts_ms"] == T + 2 * q.MINUTE and later["observed_ms"] == T + 30_000
    engine.step(s, event)
    assert s["accounts"]["P"]["settlement_pnl_usd"] == pytest.approx(1.2)
    assert not q.sealed_events(tmp_path, s, tick + 1, {CID: PAIR})


def setup(tmp_path):
    home = tmp_path / "quoter"
    home.mkdir()
    (home / "campaign.json").write_text("{}")
    db = database(home / "paper.sqlite")
    return home, db


def forbid(*args, **kwargs):
    raise AssertionError("unexpected network, wire reservation or disk scan")


def test_only_held_pending_or_uncertain_and_confirmed_eligibility(
    tmp_path, monkeypatch
):
    home, db = setup(tmp_path)
    s = state()
    assert not q.needed(state("unfilled")) and q.needed(state("pending")) == q.needed(
        state("unknown")
    ) == {CID}

    def update(snapshot):
        with db:
            q.record_interest(
                db, 10, snapshot, [dict(cid=CID, end_ms=T + 120_000)], s, {CID: PAIR}
            )

    update({"markets": {CID: {"closed": False}}, "list_complete": True})
    monkeypatch.setattr(q.fetch, "connection", forbid)
    monkeypatch.setattr(q.service, "bytes_used", forbid)
    monkeypatch.setattr(q.fetch, "exclusion_until", lambda *a, **kw: False)
    monkeypatch.setattr(q.time, "time", lambda: T / 1000)
    q.poll(tmp_path)
    update({"markets": {}, "list_complete": False})
    assert "missing_since" not in get(db, q.KEY, {})[CID]
    update({"markets": {}, "list_complete": True})
    assert get(db, q.KEY, {})[CID]["missing_since"] == 10
    q.poll(tmp_path)
    status = json.loads((home / "settlements/status.json").read_bytes())
    assert (
        status["state"] == "waiting"
        and status["due"] == 0
        and status["requests_this_run"] == 0
    )
    update({"markets": {CID: {"closed": True}}, "list_complete": True})
    assert "closed_seen_minute" in get(db, q.KEY, {})[CID]
    update({"markets": {CID: {"closed": False}}, "list_complete": True})
    assert "closed_seen_minute" not in get(db, q.KEY, {})[CID]
    db.close()


def test_guards_and_polled_confirmed_receipt(tmp_path, monkeypatch):
    home, db = setup(tmp_path)
    with db:
        put(db, q.KEY, {CID: dict(tokens=PAIR, end_ms=T - 1, missing_since=0)})
    db.close()
    guard = [True]
    used = [0]
    monkeypatch.setattr(q.fetch, "exclusion_until", lambda *a, **kw: guard[0])
    monkeypatch.setattr(q.time, "time", lambda: T / 1000)
    monkeypatch.setattr(q.service, "bytes_used", lambda: used[0])
    monkeypatch.setattr(q.fetch, "connection", forbid)
    q.poll(tmp_path)
    p = home / "settlements/status.json"
    assert json.loads(p.read_bytes())["state"] == "protected_macro_window"
    guard[0] = False
    used[0] = q.RECORDER_STOP
    q.poll(tmp_path)
    assert json.loads(p.read_bytes())["state"] == "disk_guard"
    used[0] = 0
    (home / "STOP").touch()
    q.poll(tmp_path)
    (home / "STOP").unlink()
    assert json.loads(p.read_bytes())["state"] == "campaign_paused"

    class Fake:
        def close(self):
            pass

    monkeypatch.setattr(q.fetch, "connection", Fake)
    monkeypatch.setattr(q.fetch, "reserve", lambda *a: None)
    monkeypatch.setattr(
        q, "request", lambda ids: (tokens(), T, T + 5, sha256(b"body").hexdigest())
    )
    q.poll(tmp_path)
    proof = json.loads(q.receipt_path(home, CID).read_bytes())
    assert (
        proof["yes_payout"] == 1
        and proof["observed_ms"] == T + 5
        and proof["tokens"] == PAIR
    )
    monkeypatch.setattr(q, "request", forbid)
    q.poll(tmp_path)
    assert json.loads(p.read_bytes())["requests_this_run"] == 0


@pytest.mark.parametrize("code", [403, 429])
def test_refusal_and_minimum_cooldown(tmp_path, monkeypatch, code):
    home, db = setup(tmp_path)
    with db:
        put(db, q.KEY, {CID: dict(tokens=PAIR, closed_seen_minute=1)})
    db.close()
    monkeypatch.setattr(q.time, "time", lambda: T / 1000)
    monkeypatch.setattr(q.fetch, "exclusion_until", lambda *a, **k: False)
    monkeypatch.setattr(q.service, "bytes_used", lambda: 0)

    class Fake:
        def close(self):
            pass

    monkeypatch.setattr(q.fetch, "connection", Fake)
    monkeypatch.setattr(q.fetch, "reserve", lambda *a: None)
    refusals = []
    monkeypatch.setattr(
        q.fetch, "refusal", lambda db, code, headers: refusals.append((code, headers))
    )

    def request(ids):
        raise capture.Failure("tokens", f"http_{code}", 12)

    monkeypatch.setattr(q, "request", request)
    q.poll(tmp_path)
    assert refusals and refusals[0][0] == code
    monkeypatch.setattr(q, "request", forbid)
    q.poll(tmp_path)
    assert json.loads((home / "settlements/status.json").read_text())["state"] == (
        "refused" if code == 403 else "rate_limited"
    )
    if code == 429:
        assert (
            json.loads((home / "settlements/retry.json").read_text())["until"]
            >= T / 1000 + 90
        )
