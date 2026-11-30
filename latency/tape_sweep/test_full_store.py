import gzip
import json
import sqlite3
import urllib.error

import pytest

from latency.tape_sweep import fetch, full_store as store, uncapped
from latency.tape_sweep.test_fetch import CID, apply, page, row

SALT = b"x" * 16


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "RETAIN", 2)
    monkeypatch.setattr(store, "protect", lambda: None)
    d = fetch.connection()
    store.init(d, tmp_path / "full.sqlite")
    with d:
        d.execute("INSERT INTO markets(cid, family, rank) VALUES (?, 'foo', 1)", (CID,))
        fetch.put(d, "salt", SALT.hex())
    yield d
    d.close()


def clipped(db):
    raw = {
        None: page(row(10), row(9), row(8), cursor="p1"),
        "p1": page(row(7), row(7), cursor="p2"),
        "p2": page(),
    }
    for response in raw.values():
        apply(db, response)
    return raw


def source(db):
    return [tuple(x) for x in db.execute("SELECT * FROM main.pages ORDER BY page")]


def verify(db, pull):
    store.check_market(db, store.market(db, CID), SALT, pull)


def seal(db):
    with db:
        store.put(db, "phase", "complete")
        store.put(db, "sample_blob", fetch.SAMPLE_BLOB)
    return store.require_complete(db, expected=1)


def none(*_args):
    pytest.fail("unexpected HTTP request")


@pytest.mark.parametrize("times", [[], [12], [12, 11]])
def test_no_network_for_retained_or_empty_market(db, times):
    apply(db, page(*[row(t) for t in times]))
    verify(db, none)
    assert seal(db)
    assert [r[0] for p in store.market_pages(db, CID) for r in p] == times
    assert db.execute("SELECT count(*) FROM full.pages").fetchone()[0] == 0


def test_boundary_resume_coverage_turnover_multiplicity_and_privacy(db, tmp_path):
    raw = clipped(db)
    before = source(db)
    called = []

    def interrupted(_db, _cid, cursor):
        called.append(cursor)
        if cursor == "p1":
            raise TimeoutError
        return raw[cursor]

    with pytest.raises(TimeoutError):
        verify(db, interrupted)
    assert called == [None, "p1"]
    assert db.execute("SELECT count(*) FROM full.pages").fetchone()[0] == 1
    with pytest.raises(fetch.EvidenceError, match="sealed"):
        list(store.market_pages(db, CID))
    with pytest.raises(fetch.EvidenceError, match="complete"):
        store.require_complete(db, expected=1)

    called.clear()

    def resume(_db, _cid, cursor):
        called.append(cursor)
        return raw[cursor]

    verify(db, resume)
    assert called == ["p1"]
    assert source(db) == before
    assert seal(db)
    with pytest.raises(fetch.EvidenceError):
        store.require_complete(db, expected=2)
    expected = [r for v in raw.values() for r in fetch.rows_from(v, CID, SALT)[0]]
    with store.open_readonly(tmp_path) as reader:
        assert [r for p in store.market_pages(reader, CID) for r in p] == expected
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute("DELETE FROM full.pages")
        stats = store.inventory(reader)
        assert stats["truncated_done"] == 1
        assert stats["verified_rows"] == 5 and stats["added_rows"] == 3
        assert stats["outside_usd_share_verified"] == pytest.approx(0.6)
        snap = store.snapshot_turnover(reader)
        assert snap["rows_outside_cap"] == 3 and snap["turnover_usd"] == pytest.approx(
            7
        )
        assert snap["turnover_outside_cap_share"] == pytest.approx(0.6)
        for (blob,) in reader.execute("SELECT data FROM full.pages"):
            serial = gzip.decompress(blob)
            assert (
                b"proxy_wallet" not in serial
                and b"0x" not in serial
                and b"tx-" not in serial
            )
            assert all(
                len(r) == 6 and store.PSEUDONYM.fullmatch(r[5])
                for r in json.loads(serial)
            )
    assert [r[0] for r in store.decode(before[0][-1])] == [10, 9]


def test_fully_retained_max_size_page_is_never_requeried(db, monkeypatch):
    monkeypatch.setattr(store, "PAGE_LIMIT", 2)
    apply(db, page(row(10), row(9), cursor="late"))
    last = page(row(8))
    apply(db, last)
    calls = []

    def missing(_db, _cid, cursor):
        calls.append(cursor)
        return last

    verify(db, missing)
    assert calls == ["late"]


@pytest.mark.parametrize(
    "field,problem",
    [
        ("transaction_hash", "digest"),
        ("next_cursor", "pagination"),
        ("wrong_salt", "prefix"),
    ],
)
def test_mismatch_fails_before_page_is_saved(db, field, problem):
    raw = clipped(db)
    if field == "transaction_hash":
        raw[None]["data"][2][field] = "altered"
    if field == "next_cursor":
        raw[None]["pagination"]["next_cursor"] = "altered"
    salt = b"q" * 16 if field == "wrong_salt" else SALT
    with pytest.raises(fetch.EvidenceError, match=problem):
        store.check_market(db, store.market(db, CID), salt, lambda d, c, k: raw[k])
    assert db.execute("SELECT count(*) FROM full.pages").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM full.verified").fetchone()[0] == 0


@pytest.mark.parametrize(
    "damage",
    ["base", "suffix", "suffix_and_checksum", "extra_page", "verified_turnover"],
)
def test_tampered_sealed_tape_fails_closed(db, damage):
    raw = clipped(db)
    verify(db, lambda d, c, k: raw[k])
    assert seal(db)
    with db:
        if damage == "base":
            db.execute("UPDATE main.pages SET digest=? WHERE page=0", ("0" * 64,))
        elif damage == "extra_page":
            db.execute(
                "INSERT INTO full.pages VALUES(?,111,?,1,?,?)",
                (CID, "a" * 64, b"x", "a" * 64),
            )
        elif damage == "verified_turnover":
            db.execute("UPDATE full.verified SET tail_usd=0")
        else:
            if damage == "suffix":
                db.execute("UPDATE full.pages SET data=? WHERE page=1", (b"broken",))
            else:
                tail = store.decode(
                    db.execute("SELECT data FROM full.pages WHERE page=1").fetchone()[0]
                )
                tail[0][5] = "0" * 16
                serial = store.encode(tail)
                db.execute(
                    "UPDATE full.pages SET data=?,digest=? WHERE page=1",
                    (serial, store.sha(serial)),
                )
    with pytest.raises(fetch.EvidenceError):
        list(store.market_pages(db, CID))


def test_backfill_waits_for_every_market_and_original_universe(db, monkeypatch):
    monkeypatch.setattr(store, "COUNT", 1)
    assert store.held(db)
    apply(db, page())
    assert not store.held(db)
    monkeypatch.setattr(fetch, "sample", lambda: [dict(cid=CID, fam="foo", rank=1)])
    store.check_sample(db)
    with db:
        db.execute("UPDATE markets SET rank=3")
    with pytest.raises(fetch.EvidenceError, match="universe"):
        store.check_sample(db)
    assert store.watermark(db) == SALT
    with db:
        fetch.put(db, "salt", (b"q" * 16).hex())
    with pytest.raises(fetch.EvidenceError, match="context changed"):
        store.watermark(db)


def test_shared_refusal_backoff_and_separate_request_counts(db, monkeypatch):
    clock = 100.0

    def sleep(delta):
        nonlocal clock
        clock += delta

    monkeypatch.setattr(fetch.time, "time", lambda: clock)
    monkeypatch.setattr(fetch.time, "sleep", sleep)
    assert fetch.reserve(db, "c8-full") == 100
    responses = [429, 200, 403]

    def http(d, cid, cursor, consumer):
        assert consumer == "c8-full"
        fetch.reserve(d, consumer)
        code = responses.pop(0)
        if code == 200:
            return "ok"
        raise urllib.error.HTTPError(
            "redacted", code, "refused", {"Retry-After": "120"}, None
        )

    monkeypatch.setattr(fetch, "request", http)
    assert store.pull(db, CID, None) == "ok"
    assert clock >= 221
    with pytest.raises(fetch.EvidenceError, match="403"):
        store.pull(db, CID, None)
    assert int(fetch.get(db, "full_requests")) == 4
    assert fetch.get(db, "requests") is None
    with pytest.raises(fetch.EvidenceError, match="stopped"):
        store.held(db)


def test_posthoc_waits_for_registered_result_and_lock_without_invalidation(
    db, monkeypatch
):
    apply(db, page())
    verify(db, none)
    assert seal(db)
    sleeps = []
    calls = []

    def sleep(_):
        sleeps.append(store.get(db, "posthoc"))
        with db:
            fetch.put(db, "analysis", "complete")

    def calc():
        calls.append(1)
        if len(calls) == 1:
            raise BlockingIOError()

    monkeypatch.setattr(store.time, "sleep", sleep)
    monkeypatch.setattr(uncapped, "run", calc)
    store.finish_posthoc(db)
    assert (
        store.get(db, "posthoc") == "complete" and store.get(db, "phase") == "complete"
    )
    assert sleeps == ["waiting_for_registered", "waiting_for_calculation_lock"]

    def broken():
        raise ValueError("bad evidence")

    monkeypatch.setattr(uncapped, "run", broken)
    store.finish_posthoc(db)
    assert store.get(db, "posthoc") == "needs_review" and store.require_complete(
        db, expected=1
    )


def test_restarted_complete_worker_repairs_summary_and_resumes_posthoc(
    db, monkeypatch, tmp_path
):
    apply(db, page())
    verify(db, none)
    assert seal(db)
    with db:
        fetch.put(db, "analysis", "complete")
    original = store.require_complete
    monkeypatch.setattr(store, "require_complete", lambda d: original(d, expected=1))
    calls = []
    monkeypatch.setattr(uncapped, "run", lambda: calls.append("posthoc"))
    monkeypatch.setattr(store, "pull", none)
    store.run()
    assert calls == ["posthoc"]
    assert (
        json.loads((tmp_path / "full-store-summary.json").read_text())[
            "verified_markets"
        ]
        == 1
    )


def test_worker_starts_once_after_primary_and_pauses_for_disk(
    db, monkeypatch, tmp_path
):
    monkeypatch.setattr(store, "COUNT", 1)
    original = store.require_complete
    monkeypatch.setattr(
        store, "require_complete", lambda conn: original(conn, expected=1)
    )
    monkeypatch.setattr(fetch, "sample", lambda: [dict(cid=CID, fam="foo", rank=1)])
    after = page(row(10), row(9), row(8))
    phases = []
    requests = []
    posthoc = []

    def wait(_delay):
        phase = store.get(db, "phase")
        phases.append(phase)
        if phase == "waiting_for_primary":
            assert requests == []
            apply(db, after)
            with db:
                fetch.put(db, "analysis", "complete")

    def read(conn, market, cursor):
        assert not store.held(conn) and store.get(conn, "phase") == "backfilling"
        requests.append(cursor)
        return after

    disk = iter([False, True])
    monkeypatch.setattr(store, "enough_disk", lambda: next(disk))
    monkeypatch.setattr(store.time, "sleep", wait)
    monkeypatch.setattr(store, "pull", read)
    monkeypatch.setattr(uncapped, "run", lambda: posthoc.append(True))
    store.run()
    assert phases == ["waiting_for_primary", "waiting_for_disk"] and requests == [None]
    assert posthoc == [True]
    assert (
        store.get(db, "phase") == "complete" and store.get(db, "posthoc") == "complete"
    )
    assert original(db, expected=1)
    assert [r[0] for p in store.market_pages(db, CID) for r in p] == [10, 9, 8]
    assert (
        json.loads((tmp_path / "full-store-summary.json").read_text())["added_rows"]
        == 1
    )


def test_parallel_backfill_seals_completed_markets_but_withholds_sample_verdict(
    db, monkeypatch, tmp_path
):
    cid2 = "0x" + "d" * 64
    with db:
        db.execute("INSERT INTO markets(cid,family,rank) VALUES(?,'foo',2)", (cid2,))
        fetch.put(db, "analysis", "complete")
    sample = [dict(cid=CID, fam="foo", rank=1), dict(cid=cid2, fam="foo", rank=2)]
    monkeypatch.setattr(store, "COUNT", 2)
    monkeypatch.setattr(fetch, "sample", lambda: sample)
    original = store.require_complete
    monkeypatch.setattr(
        store, "require_complete", lambda conn: original(conn, expected=2)
    )
    first = page(row(10), row(9), row(8))
    apply(db, first)
    requests = []
    posthoc = []
    waits = []

    def pull(conn, cid, cursor):
        assert cid == CID and cursor is None and store.held(conn)
        with pytest.raises(fetch.EvidenceError, match="no completed"):
            store.require_complete(conn)
        assert not (tmp_path / "full-store-summary.json").exists()
        requests.append(cid)
        return first

    def wait(_):
        assert not posthoc and list(store.market_pages(db, CID))
        assert store.get(db, "phase") == "waiting_for_primary"
        with pytest.raises(fetch.EvidenceError):
            store.require_complete(db)
        waits.append(1)
        with db:
            m = db.execute("SELECT * FROM markets WHERE cid=?", (cid2,)).fetchone()
            fetch.record_page(db, m, page(), SALT)

    monkeypatch.setattr(store.time, "sleep", wait)
    monkeypatch.setattr(store, "pull", pull)
    monkeypatch.setattr(store, "enough_disk", lambda: True)
    monkeypatch.setattr(uncapped, "run", lambda: posthoc.append(1))
    store.run()
    assert requests == [CID] and waits == posthoc == [1]
    assert original(db, expected=2) and store.get(db, "posthoc") == "complete"
