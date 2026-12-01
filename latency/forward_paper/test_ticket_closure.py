import asyncio
import json
import sqlite3
import time
from contextlib import closing
from unittest.mock import AsyncMock

import pytest

from latency.forward_paper import service, ticket_closure
from latency.forward_paper.engine import Engine
from latency.forward_paper.minute_io import minute_files, read_minute
from latency.forward_paper.test_engine import TD, market, pair


def test_hot_closure_preserves_old_decisions_and_allows_settlement(tmp_path):
    path = tmp_path / "decisions.sqlite"
    output = []
    worker = Engine(path, output.append)
    assert worker.offer(market(), pair(), TD) == TD + 2000
    old_seen = worker.db.execute("SELECT id FROM paper_seen").fetchall()
    old_pending = worker.pending()
    with closing(sqlite3.connect(path)) as operator:
        assert ticket_closure.status(operator) == {"lead": 3, "active": False}
        ticket_closure.apply(operator)
        receipt = ticket_closure.status(operator)
        assert (
            receipt["active"] and receipt["seen_at_closure"] == receipt["seen_now"] == 1
        )
        assert receipt["pending_tickets_now"] == 1 and worker.pending() == old_pending
        ticket_closure.apply(operator)
        assert ticket_closure.status(operator) == receipt
        assert ticket_closure.effective_leads([1, 2], path) == [1, 2, 3]
        assert ticket_closure.heartbeat_leads({"state": "protected"}, path) == [1, 2, 3]
        assert ticket_closure.heartbeat_leads({"state": "disk"}, path) == [1, 2, 3]
        for period in ("preliminary", f"formal-{TD}"):
            fresh = dict(market(), condition_id="fresh", study_period=period)
            assert worker.offer(fresh, pair(), TD + 1) is None
            assert worker.offer(fresh, pair(bid=".90"), TD + 2) is None
        assert worker.db.execute("SELECT id FROM paper_seen").fetchall() == old_seen
        assert not output and worker.pending() == old_pending
        assert worker.settle_due(TD + 2000, lambda *_: pair()) == 1
        assert [(r["id"], r["status"]) for r in output] == [(old_seen[0][0], "filled")]
        assert ticket_closure.status(operator)["pending_tickets_now"] == 0
        worker.db.close()
        worker = Engine(path, output.append)
        assert worker.offer(fresh, pair(), TD + 3000) is None
        for period in ("preliminary", f"formal-{TD}"):
            # A matching digit inside a condition ID is not a strategy prefix.
            other = dict(market(2), condition_id="3", study_period=period)
            books = pair()
            books["d"]["asks"] = [[".60", 20]]
            assert worker.offer(other, books, TD + 3000) == TD + 5000
        assert ticket_closure.status(operator)["seen_now"] == 1
        worker.db.close()


def test_locked_ledger_leaves_panel_responsive(tmp_path):
    path = tmp_path / "decisions.sqlite"
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        start = time.monotonic()
        assert ticket_closure.effective_leads([1, 2], path) is None
        assert time.monotonic() - start < 0.5


def test_new_service_session_preserves_c11_raw_polls_after_closure(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(service, "DATA", tmp_path)
    monkeypatch.setattr(service, "ms", lambda: TD)
    (tmp_path / "raw").mkdir()
    run = service.Run()
    try:
        assert ticket_closure.status(run.engine.db)["active"]
        m = dict(market(), asset="BTC")
        run.state[3][m["condition_id"]] = m
        books = {
            token: dict(book, condition_id="cid") for token, book in pair().items()
        }
        monkeypatch.setattr(service, "rest_books", lambda tokens: (TD, books))
        monkeypatch.setattr(
            service.asyncio,
            "sleep",
            AsyncMock(side_effect=[None, asyncio.CancelledError()]),
        )
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(run.polls(3))
        assert ticket_closure.status(run.engine.db)["seen_now"] == 0
    finally:
        run.j.close()
        run.engine.db.close()
    (minute,) = minute_files(tmp_path / "raw")
    with read_minute(minute) as data:
        assert [json.loads(line) for line in data] == [
            {"type": "poll", "ts_ms": TD, "lead": 3, "books": books}
        ]
