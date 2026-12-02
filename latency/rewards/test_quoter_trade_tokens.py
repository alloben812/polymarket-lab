import json
import pytest
from contextlib import closing

from . import trades
from .quoter_account import print_receipt
from .quoter_store import database, pack, put, unpack
from .quoter_trade_tokens import paper_tokens
from .quoter_variants import account_home, commit_intent
from .test_quoter_capture import plans

GUKESH = "0x" + "a" * 64
OTHER = "0x" + "b" * 64
THIRD = "0x" + "c" * 64
START = 1020


def prepare(root, name):
    path = account_home(root / "quoter", name) / "paper.sqlite"
    path.parent.mkdir(exist_ok=True, parents=True)
    return database(path)


def decide(db, name, minute, roster, rows, reason="sealed"):
    at = minute * 60_000 - 500
    ranked = minute - minute % 60
    payload = dict(
        evaluated_ms=at,
        ranked_minute=ranked,
        roster=roster,
        source_minute=minute - 1,
        source_finished_ms=at - 1,
        rows=[dict(cid=cid, tokens=tokens, book_ms=at - 2) for cid, tokens in rows],
    )
    if name != "A" and reason == "sealed":
        payload.update(strategy=name)
        payload.update(commit_intent(db, minute, payload, lambda: at + 1))
    with db:
        db.execute(
            "INSERT INTO decisions VALUES (?,?,?,?)",
            (minute, at, reason, pack(payload)),
        )


def account(db, minute, held):
    audit = dict(summary={"p": dict(open_inventory=[dict(cid=cid) for cid in held])})
    with db:
        db.execute(
            "INSERT INTO accounted VALUES(?,?,?)", (minute, pack([]), pack(audit))
        )


def test_continuation_captures_v_hourly_pair_with_no_current_price(
    tmp_path, monkeypatch
):
    plans(tmp_path)
    tick = START + 20
    with closing(prepare(tmp_path, "V")) as db:
        decide(db, "V", START, [GUKESH], [(GUKESH, ["11", "12"])])
        decide(db, "V", tick, [GUKESH], [])
    monkeypatch.setattr(trades, "bytes_used", lambda: 0)
    monkeypatch.setattr(trades.time, "time", lambda: (tick + 4) * 60)
    monkeypatch.setattr(trades.fetch, "exclusion_until", lambda *a, **k: False)
    monkeypatch.setattr(trades.fetch, "reserve", lambda *_: None)
    monkeypatch.setattr(
        trades.fetch,
        "connection",
        lambda: type("Conn", (), {"close": lambda self: None})(),
    )
    page = [
        (tick + 1, GUKESH, "11"),
        (tick, GUKESH, "12"),
        (tick, OTHER, "11"),
        (tick, GUKESH, "99"),
        (tick, "0xabc", "12"),
        (tick - 1, GUKESH, "11"),
    ]
    calls = []

    def request(self, *args, **kwargs):
        calls.append(kwargs["query"])
        data = [
            dict(
                timestamp=t * 60,
                condition_id=cid,
                token_id=token,
                side="SELL",
                price=0.2,
                size=4,
            )
            for t, cid, token in page
        ]
        return {"data": data, "pagination": {}}, 1, 2

    monkeypatch.setattr(trades.capture.Client, "request", request)
    trades.run(root=tmp_path, slot_range=(tick, tick + 1))
    seal = print_receipt(tmp_path, tick)
    assert seal["counts"] == {GUKESH: 2, OTHER: 1}
    assert seal["rewarded_prints"] == [[tick * 60, GUKESH, "12", "SELL", 0.2, 4]]
    assert seal["paper_pair_prints"] == seal["paper_pair_markets"] == 1
    assert seal["unavailable_paper_accounts"] == ["A", "B"]
    assert seal["unresolved_other_rows"] == 1 and seal["token_remapped_rows"] == 0
    assert calls == [{"taker_only": "true", "limit": 1000}]
    original = trades.slot_path(tmp_path, tick).read_bytes()
    trades.run(root=tmp_path, slot_range=(tick, tick + 1))
    assert len(calls) == 1 and trades.slot_path(tmp_path, tick).read_bytes() == original


def test_account_conflicts_late_rows_and_known_listing_take_precedence(tmp_path):
    plans(tmp_path)
    with closing(prepare(tmp_path, "A")) as a, closing(prepare(tmp_path, "B")) as b:
        decide(
            a,
            "A",
            START,
            [GUKESH, OTHER],
            [(GUKESH, ["11", "12"]), (OTHER, ["21", "22"])],
        )
        decide(b, "B", START, [THIRD], [(THIRD, ["31", "32"])])
        assert len(paper_tokens(tmp_path, START, {})[0]) == 6
        # The new pair exists only after START. One shared token invalidates both supplementary CIDs.
        decide(b, "B", START + 1, [THIRD], [(THIRD, ["11", "32"])])
        assert paper_tokens(tmp_path, START + 1, {})[0] == {"21": OTHER, "22": OTHER}
        assert len(paper_tokens(tmp_path, START, {})[0]) == 6
        assert paper_tokens(tmp_path, START + 1, {"22": THIRD})[0] == {}
        (tmp_path / "slots" / f"{START + 1}.json").write_text(
            json.dumps({"routing_conflict_cids": [OTHER]})
        )
        assert paper_tokens(tmp_path, START + 1, {})[0] == {}
        with b:
            b.execute(
                "UPDATE intent_commitments SET sha256='bad' WHERE minute=?", (START,)
            )
        ids, missing = paper_tokens(tmp_path, START, {})
        assert THIRD not in ids.values() and "B" in missing
        with a:
            a.execute(
                "UPDATE decisions SET observed_ms=? WHERE minute=?",
                (START * 60_000, START),
            )
        assert paper_tokens(tmp_path, START, {})[0] == {}


def test_open_position_survives_hour_change_without_borrowing_future_checkpoint(
    tmp_path,
):
    plans(tmp_path)
    with closing(prepare(tmp_path, "B")) as b:
        decide(b, "B", START - 60, [GUKESH], [(GUKESH, ["11", "12"])])
        account(b, START - 2, [GUKESH])
        with b:
            put(b, "settlement_interest", {GUKESH: {"tokens": ["11", "12"]}})
        decide(b, "B", START, [], [])
        assert set(paper_tokens(tmp_path, START, {})[0]) == {"11", "12"}
        account(b, START + 2, [])
        with b:
            put(b, "settlement_interest", {GUKESH: {"tokens": ["91", "92"]}})
        assert set(paper_tokens(tmp_path, START, {})[0]) == {"11", "12"}
        assert not paper_tokens(tmp_path, START + 3, {})[0]


def test_missing_or_late_book_does_not_revoke_a_known_pair(tmp_path):
    plans(tmp_path)
    with closing(prepare(tmp_path, "A")) as db:
        decide(db, "A", START, [GUKESH], [(GUKESH, ["11", "12"])])
        for i, book_ms in [(1, None), (2, (START + 2) * 60_000)]:
            decide(db, "A", START + i, [GUKESH], [(GUKESH, ["91", "92"])])
            payload = unpack(
                db.execute(
                    "SELECT payload FROM decisions WHERE minute=?", (START + i,)
                ).fetchone()[0]
            )
            payload["rows"][0]["book_ms"] = book_ms
            with db:
                db.execute(
                    "UPDATE decisions SET payload=? WHERE minute=?",
                    (pack(payload), START + i),
                )
            assert paper_tokens(tmp_path, START + i, {})[0] == {
                "11": GUKESH,
                "12": GUKESH,
            }
        payload["rows"][0]["reason"] = "source_conflict"
        with db:
            db.execute(
                "UPDATE decisions SET payload=? WHERE minute=?",
                (pack(payload), START + 2),
            )
        assert not paper_tokens(tmp_path, START + 2, {})[0]


def test_historical_held_conflict_is_visible_beyond_latest_pair(tmp_path):
    plans(tmp_path)
    with closing(prepare(tmp_path, "A")) as a:
        decide(a, "A", START - 60, [GUKESH], [(GUKESH, ["11", "12"])])
        decide(a, "A", START - 1, [GUKESH], [(GUKESH, ["91", "92"])])
        account(a, START - 1, [GUKESH])
        account(a, START + 2, [])
        decide(a, "A", START, [], [])
        assert not paper_tokens(tmp_path, START, {})[0]


def test_legacy_summary_without_inventory_keeps_timely_roster(tmp_path):
    plans(tmp_path)
    with closing(prepare(tmp_path, "A")) as a:
        with a:
            a.execute(
                "INSERT INTO accounted VALUES(?,?,?)",
                (START - 1, pack([]), pack({"summary": {"P": {}}})),
            )
        decide(a, "A", START, [GUKESH], [(GUKESH, ["11", "12"])])
        assert paper_tokens(tmp_path, START, {}) == (
            {"11": GUKESH, "12": GUKESH},
            ["B", "V"],
        )


def test_temporarily_locked_account_does_not_seal_until_retry(tmp_path):
    plans(tmp_path)
    with closing(prepare(tmp_path, "A")) as a:
        decide(a, "A", START, [GUKESH], [(GUKESH, ["11", "12"])])
        # Journal mode DELETE makes an exclusive writer block actual read-only SQLite queries.
        a.execute("PRAGMA journal_mode=DELETE")
        a.execute("BEGIN EXCLUSIVE")
        page_calls = []

        def page(cursor):
            page_calls.append(cursor)
            rows = [
                dict(
                    timestamp=t * 60,
                    condition_id=GUKESH,
                    token_id="11",
                    side="BUY",
                    price=0.40,
                    size=4,
                )
                for t in (START + 1, START, START - 1)
            ]
            return {"data": rows, "pagination": {}}, 0, 0

        with pytest.raises(ValueError, match="temporarily locked"):
            trades.traverse(tmp_path, START, START + 1, page, paper=True)
        assert not trades.slot_path(tmp_path, START).exists() and page_calls == []
        a.rollback()
        trades.traverse(tmp_path, START, START + 1, page, paper=True)
        assert print_receipt(tmp_path, START)["paper_pair_prints"] == 1
        assert page_calls == [None]
