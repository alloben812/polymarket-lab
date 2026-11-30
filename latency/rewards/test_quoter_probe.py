import json

import pytest

from latency.rewards import capture, quoter_probe as probe
from latency.rewards.quoter_store import database, pack

TICK = 29934612
T = TICK * 60_000
CID = "0x" + "1" * 64


class Clock:
    def __init__(self):
        self.t = T + 24_000

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += round(seconds * 1000)


def setup(root, rows=None):
    home = root / "quoter"
    home.mkdir()
    (home / "campaign.json").write_text(json.dumps({"start_minute": TICK}))
    db = database(home / "paper.sqlite")
    source = (
        rows
        if rows is not None
        else [dict(cid=CID, tokens=["11", "22"], eligible=True)]
    )
    with db:
        db.execute(
            "INSERT INTO decisions VALUES(?,?,?,?)",
            (TICK, T - 1, "ok", pack(dict(rows=source, evaluated_ms=T - 1))),
        )
    db.close()
    return home


def book(token, px, ask, at):
    return dict(
        asset_id=token,
        market=CID,
        timestamp=str(at),
        bids=[{"price": px, "size": "10"}],
        asks=[{"price": ask, "size": "10"}],
        tick_size=".01",
    )


class Client:
    def __init__(self, clock, delay=200, error=None):
        self.clock = clock
        self.delay = delay
        self.error = error
        self.calls = 0

    def request(self, stage, deadline, body):
        self.calls += 1
        assert stage == "books" and body == [{"token_id": "11"}, {"token_id": "22"}]
        assert deadline == (T + 30_000) / 1000
        sent = self.clock.t
        self.clock.t += self.delay
        if self.error:
            raise self.error
        return (
            [book("11", ".42", ".65", sent), book("22", ".35", ".58", sent)],
            sent,
            self.clock.t,
        )


def call(root, clock, client, **kw):
    return probe.probe(
        root,
        TICK,
        now=clock.now,
        sleep=clock.sleep,
        client=client,
        check_disk=kw.get("disk", lambda _: True),
    )


def test_future_free_one_batch_and_repeat_uses_seal(tmp_path):
    clock = Clock()
    home = setup(tmp_path)
    client = Client(clock)
    r = call(tmp_path, clock, client)
    assert r["status"] == "complete" and r["requested_tokens"] == 2
    data = probe.read_sample(home, TICK)[CID]
    assert data["mid"] == pytest.approx(0.535) and data["age_ms"] == 800
    assert data["sent_ms"] == T + 29000 and data["book_ms"] == T + 29200
    assert call(tmp_path, clock, client) == r and client.calls == 1


def test_late_response_never_scores(tmp_path):
    c = Clock()
    home = setup(tmp_path)
    api = Client(c, delay=1200)
    r = call(tmp_path, c, api)
    assert (
        r["status"] == "late_response"
        and r["age_ms"] == -200
        and not probe.read_sample(home, TICK)
    )


def test_no_order_no_network_and_disk_guard(tmp_path):
    c = Clock()
    setup(tmp_path, [])
    api = Client(c)
    assert call(tmp_path, c, api)["status"] == "empty_roster" and api.calls == 0
    root = tmp_path / "new"
    root.mkdir()
    setup(root)
    assert (
        call(root, c, api, disk=lambda root: False)["status"] == "disk_guard"
        and api.calls == 0
    )


def test_shared_refusal_stops_both_and_request_is_not_retried(tmp_path):
    c = Clock()
    setup(tmp_path)
    api = Client(c, error=capture.Failure("books", "http_403"))
    assert (
        call(tmp_path, c, api)["status"] == "http_403"
        and (tmp_path / "refused.json").exists()
    )
    assert call(tmp_path, c, api)["status"] == "http_403" and api.calls == 1
    assert probe.guard(tmp_path, TICK, c.now() / 1000) == "clob_refused"


def test_wrong_mirror_duplicate_identity_and_future_venue_time():
    mapping = {"11": (CID, 0), "22": (CID, 1)}
    y = book("11", ".42", ".65", T)
    n = book("22", ".35", ".58", T)
    assert not probe.pair_books([y, n, y], mapping, T)
    assert not probe.pair_books([y, dict(n, timestamp=str(T + 1))], mapping, T)
    assert not probe.pair_books([y, book("22", ".34", ".58", T)], mapping, T)
    with pytest.raises(ValueError, match="foreign"):
        probe.pair_books([book("33", ".35", ".58", T)], mapping, T)
