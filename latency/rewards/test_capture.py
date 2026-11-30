import json

import pytest

from . import capture, service, trades

CID = "0x" + "ab" * 32
CID2 = "0x" + "cd" * 32
TICK = 40_000_000
A = TICK * 60 * 1000


def config(cid=CID):
    return dict(
        condition_id=cid,
        rewards_config=[
            dict(
                rate_per_day=20,
                asset_address="public-reward-token",
                start_date="1970-01-01",
                end_date="2500-01-01",
            )
        ],
        total_daily_rate=20,
        rewards_min_size=10,
        rewards_max_spread=3,
    )


class Fake:
    def __init__(self, gamma=True, second=False, skip_book=False, refuse=None):
        self.requests = 0
        self.has_gamma = gamma
        self.second = second
        self.skip_book = skip_book
        self.refuse = refuse

    def request(self, stage, deadline, query=None, body=None, market_id=None):
        self.requests += 1
        if self.refuse == stage:
            raise capture.Failure(stage, "http_403")
        if stage == "current":
            result = {"data": [config()], "next_cursor": "LTE="}
        if stage == "multi":
            result = {
                "data": [
                    dict(
                        config(),
                        tokens=[
                            {"token_id": "11", "outcome": "Yes"},
                            {"token_id": "12", "outcome": "No"},
                        ],
                        market_slug="test",
                        question="Test market",
                    )
                ],
                "next_cursor": "LTE=",
            }
            if self.second:
                result["data"].append(
                    dict(
                        config(CID2),
                        tokens=[
                            {"token_id": "21", "outcome": "Yes"},
                            {"token_id": "22", "outcome": "No"},
                        ],
                    )
                )
        if stage == "gamma":
            result = (
                [
                    dict(
                        conditionId=CID,
                        clobTokenIds='["11","12"]',
                        outcomes='["Yes","No"]',
                        tags=[{"slug": "weather"}],
                        question="A market?",
                        proxyWallet="secret",
                        events=[],
                        clobRewards=[dict(rewardsDailyRate=20)],
                    )
                ]
                if self.has_gamma
                else []
            )
        if stage == "books":
            result = [
                dict(
                    market=CID if t["token_id"] in ("11", "12") else CID2,
                    asset_id=t["token_id"],
                    bids=[{"price": "0.4", "size": "100"}],
                    asks=[{"price": "0.6", "size": "20"}],
                    unneeded="do not save",
                )
                for t in body
                if not (self.skip_book and t["token_id"] == "12")
            ]
        return result, A + self.requests, A + self.requests + 1


def test_full_seal_and_whitelists(tmp_path):
    info = capture.capture(Fake(), TICK, tmp_path)
    assert info["complete"] and info["books_complete"] and info["both_books"] == 1
    p = next((tmp_path / "minutes").glob("*.zst"))
    assert service.sealed(p, TICK) == info
    with capture.records(p) as rows:
        all_rows = list(rows)
    assert [r["type"] for r in all_rows] == [
        "start",
        "current",
        "multi",
        "books",
        "gamma",
        "end",
    ]
    assert "secret" not in str(all_rows) and "do not save" not in str(all_rows)
    assert all_rows[4]["markets"][0]["tags"] == ["weather"]
    assert all_rows[3]["books"][0]["bids"] == [["0.4", "100"]]
    with pytest.raises(ValueError):
        capture.capture(Fake(), TICK, tmp_path)


def test_missing_gamma_retains_both_censuses_and_books(tmp_path):
    info = capture.capture(Fake(gamma=False, second=True), TICK, tmp_path)
    assert info["multi_only"] == 1 and info["eligible"] == 2
    assert info["fallback_markets"] == 2 and info["both_books"] == 2
    assert info["books_complete"] and not info["complete"]


def test_absent_side_keeps_full_denominator(tmp_path):
    info = capture.capture(Fake(skip_book=True), TICK, tmp_path)
    assert info["book_tokens"] == 1 and info["both_books"] == 0
    assert info["eligible"] == 1 and not info["books_complete"]


def test_terminal_refusal_and_saved_rate(tmp_path, monkeypatch):
    fake = Fake(refuse="gamma")
    info = capture.capture(fake, TICK, tmp_path)
    assert fake.requests == 4 and info["errors"][0]["reason"] == "http_403"
    monkeypatch.setattr(service.time, "time", lambda: 1000)
    service.respect_refusal(tmp_path, capture.Failure("gamma", "http_429", 20))
    limited = service.load(tmp_path / "rate.json", {})
    assert limited["until"] == 1090 and limited["gap"] == 2 * capture.DEFAULT_GAP
    service.respect_refusal(tmp_path, capture.Failure("gamma", "http_429", 150))
    assert service.load(tmp_path / "rate.json", {})["until"] == 1150
    service.respect_refusal(tmp_path, capture.Failure("gamma", "http_403"))
    assert service.load(tmp_path / "refused.json", {})["reason"] == "http_403"


def test_restart_receipt_and_interrupted_file(tmp_path):
    d = tmp_path / "minutes"
    d.mkdir()
    (d / f"{TICK}.jsonl.zst.open").write_bytes(b"partial")
    info = capture.capture(Fake(), TICK, tmp_path)
    assert next(d.glob("*.partial")).read_bytes() == b"partial"
    service.record_slot(tmp_path, info)
    service.record_slot(tmp_path, info)
    assert len((tmp_path / "coverage.jsonl").read_text().splitlines()) == 1
    assert service.observe(Fake(), tmp_path, TICK, (TICK + 1) * 60, {}) == info


def test_trade_count_ties_boundaries_no_double_ingestion(tmp_path, monkeypatch):
    (tmp_path / "trades").mkdir()
    monkeypatch.setattr(trades, "market_tokens", lambda *_: {"11": CID})

    def row(t, cid=CID):
        return {
            "timestamp": t,
            "condition_id": cid,
            "token_id": "11",
            "side": "BUY",
            "size": 2,
            "price": 0.5,
            "transaction_hash": "never persisted",
            "proxy_wallet": "never persisted",
        }

    pages = {
        None: ([row(180), row(179), row(120)], "p1"),
        "p1": ([row(120), row(119), row(60, "0x123"), row(59)], "p2"),
    }

    def fetch(cursor):
        rows, nxt = pages[cursor]
        return {"data": rows, "pagination": {"next_cursor": nxt}}, 0, 123

    trades.traverse(tmp_path, 1, 3, fetch)
    trades.traverse(tmp_path, 1, 3, fetch)
    assert trades.counts(tmp_path, 1, 3) == ({CID: 5}, {1, 2})
    assert trades.counts(tmp_path, 2, 3) == ({CID: 3}, {2})
    assert trades.counts(tmp_path, 3, 5) == ({}, set())
    import zstandard

    doc = json.loads(
        zstandard.ZstdDecompressor().decompress(
            trades.slot_path(tmp_path, 1).read_bytes()
        )
    )
    assert doc["token_remapped_rows"] == 1 and len(doc["rewarded_prints"]) == 2
    assert "never persisted" not in str(doc)


def test_insufficient_or_out_of_order_keyset_never_seals(tmp_path, monkeypatch):
    monkeypatch.setattr(trades, "market_tokens", lambda *_: {})
    (tmp_path / "trades").mkdir()
    rows = [dict(timestamp=t, condition_id=CID, token_id="11") for t in (180, 173, 177)]
    with pytest.raises(ValueError, match="out-of-order"):
        trades.traverse(
            tmp_path,
            2,
            3,
            lambda *_: ({"data": rows, "pagination": {"next_cursor": None}}, 0, 1),
        )
    assert not trades.slot_path(tmp_path, 2).exists()


def test_capture_rejects_protected_release(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    now = datetime(2026, 12, 1, 15, 0, tzinfo=UTC).timestamp()
    info = service.observe(Fake(), tmp_path, int(now // 60), now, {})
    assert info["reason"] == "protected_macro_window"


def test_due_offline_report_runs_while_public_tape_is_blocked(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(service, "exclusion_until", lambda *a, **k: 0)
    monkeypatch.setattr(service.time, "time", lambda: (TICK + 120) * 60)
    service.write_json(
        tmp_path / "campaign.json", {"start_minute": TICK, "end_minute": TICK + 1440}
    )
    service.write_json(tmp_path / "status.json", {"last_processed_minute": TICK + 119})

    def blocked(*a, **k):
        raise AssertionError("offline reporting entered the network queue")

    monkeypatch.setattr(trades, "run", blocked)
    commands = []

    def report(args, **kwargs):
        commands.append(args)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(service.subprocess, "run", report)
    service.maintain(tmp_path)
    assert len(commands) == 1 and commands[0][-3:] == [
        "latency.rewards.protocol_report",
        "--hours",
        "2",
    ]
    assert (
        service.load(tmp_path / "report-2h-status.json", {})["missing_trade_minutes"]
        == 120
    )
    service.maintain(tmp_path)
    assert len(commands) == 1
    (tmp_path / "trades").mkdir()
    for minute in range(TICK, TICK + 120):
        trades.slot_path(tmp_path, minute).touch()
    service.maintain(tmp_path)
    assert (
        len(commands) == 2
        and not service.load(tmp_path / "report-2h-status.json", {})[
            "missing_trade_minutes"
        ]
    )


def test_gamma_deadline_preserves_current_only_and_multi_books_for_report(tmp_path):
    from latency.rewards.protocol_report import snapshot

    class Deadline(Fake):
        def request(self, stage, deadline, query=None, body=None, market_id=None):
            if stage == "current":
                self.requests += 1
                return (
                    {"data": [config(), config(CID2)], "next_cursor": "LTE="},
                    A,
                    A + 1,
                )
            if stage == "gamma" and query["condition_ids"] == [CID2]:
                self.requests += 1
                return (
                    [
                        dict(
                            conditionId=CID2,
                            clobTokenIds='["21","22"]',
                            outcomes='["Yes","No"]',
                            tags=[],
                        )
                    ],
                    A + 2,
                    A + 3,
                )
            if stage == "gamma":
                assert query["condition_ids"] == [CID]
                self.requests += 1
                return [], A + 59_990, A + 60_002
            return super().request(stage, deadline, query, body, market_id)

    info = capture.capture(Deadline(), TICK, tmp_path)
    assert (
        info["books_complete"] and info["book_tokens"] == 4 and info["both_books"] == 2
    )
    assert (
        info["gamma_markets"] == 1
        and info["gamma_not_observed"] == 1
        and not info["complete"]
    )
    assert info["errors"] == [
        dict(stage="gamma", reason="late_response", retry_after_s=0)
    ]
    path = next((tmp_path / "minutes").glob("*.zst"))
    conf, meta, books, _, _ = snapshot(path, TICK)
    assert (
        len(conf) == 2
        and set(meta[CID]["tokens"]) == {"11", "12"}
        and set(meta[CID2]["tokens"]) == {"21", "22"}
    )
    assert all(len(pair) == 2 for pair in books.values())
    assert trades.market_tokens(tmp_path, TICK) == {
        "11": CID,
        "12": CID,
        "21": CID2,
        "22": CID2,
    }


def test_hourly_roster_moves_only_fresh_gamma_before_books(tmp_path):
    from contextlib import closing
    from .quoter_store import database, put

    hour = TICK // 60
    home = tmp_path / "quoter"
    home.mkdir()
    with closing(database(home / "paper.sqlite")) as db:
        for t, h, expected in [
            (TICK + 1, hour, []),
            (TICK - 60, hour - 1, []),
            (TICK, hour, [CID]),
        ]:
            put(db, "roster", {"hour": h, "ranked_minute": t, "cids": [CID]})
            db.commit()
            assert capture.hourly_paper_roster(tmp_path, TICK) == expected

    class WithCutoff(Fake):
        def request(self, stage, deadline, query=None, body=None, market_id=None):
            if stage == "books":
                self.requests += 1
                raise capture.Failure("books", "minute_deadline")
            return super().request(stage, deadline, query, body, market_id)

    info = capture.capture(WithCutoff(), TICK, tmp_path)
    assert (
        info["requests"] == 4 and info["gamma_markets"] == 1 and info["both_books"] == 0
    )
    with capture.records(next((tmp_path / "minutes").glob("*.zst"))) as records:
        raw = list(records)
    assert [r["type"] for r in raw] == ["start", "current", "multi", "gamma", "end"]
    assert [m["conditionId"] for m in raw[3]["markets"]] == [CID]

    # A fresh empty or closed response cannot manufacture the active flag.
    other = tmp_path / "absent"
    (other / "quoter").mkdir(parents=True)
    with closing(database(other / "quoter" / "paper.sqlite")) as db:
        put(db, "roster", {"hour": hour, "ranked_minute": TICK, "cids": [CID]})
        db.commit()
    assert capture.capture(WithCutoff(gamma=False), TICK, other)["gamma_markets"] == 0


def test_early_gamma_preserves_routing_and_total_request_budget():
    from math import ceil

    markets = list(range(231))
    for n in range(100):
        unrouted = markets[:n]
        roster = [1, 224, 230, 303]
        early = capture.early_gamma_batch(markets, unrouted, roster)
        assert len(early) <= 80 and len(early) == len(set(early))
        assert early[: min(n, 80)] == unrouted[:80]
        assert set(early).issubset(markets)
        if 0 < n < 77:
            assert 224 in early and 230 in early
        before = bool(n) + ceil((len(markets) - min(n, 80)) / 80)
        after = bool(early) + ceil((len(markets) - len(early)) / 80)
        assert after <= before
    assert capture.early_gamma_batch(markets, [], [303]) == []
    assert capture.early_gamma_batch(markets, [], []) == []
