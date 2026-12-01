from datetime import UTC, datetime
import json

import pytest
import zstandard

from latency.run import load_json, write_json
from . import competition_age as c
from .hourly_pool_share import observation

A, B, C = ("0x" + v * 64 for v in ("1", "2", "3"))


def gamma(cid, created="2026-12-01T01:00:00.123456+01:00"):
    return dict(
        conditionId=cid,
        slug=cid[-2:],
        createdAt=created,
        clobTokenIds='["2","1"]',
        outcomes='["No","Yes"]',
        events=[{"createdAt": "2020-01-01T00:00:00Z"}],
    )


def test_authoritative_timestamp_id_epoch_and_orientation():
    m = c.market_metadata(gamma(A))
    assert (m["created_ms"], m["tokens"]) == (1796083200123, ["1", "2"])
    unrouted = c.market_metadata({**gamma(A), "clobTokenIds": None})
    assert unrouted["created_ms"] == m["created_ms"] and unrouted["tokens"] == []
    with pytest.raises(ValueError, match="timezone"):
        c.market_metadata(gamma(A, "2026-12-01T00:00:00"))
    with pytest.raises(ValueError, match="conditionId"):
        c.market_metadata(gamma("bad"))


def test_gamma_lookup_queries_specific_ids_and_reuses_cache(tmp_path, monkeypatch):
    class Client:
        def request(self, stage, deadline, query):
            assert stage == "gamma"
            if query.get("closed") == "true":
                assert query["condition_ids"] == [B, C]
                return [gamma(B)], 200, 250
            assert query["condition_ids"] == [A, B, C]
            return [gamma(A)], 100, 150

    monkeypatch.setattr(c, "Client", Client)
    saved = c.collect_dates(tmp_path, {A, B, C})
    assert sorted(saved) == [A, B] and saved[A]["retrieved_ms"] == 150
    assert sorted(c.collect_dates(tmp_path, {A, B})) == [A, B]
    assert c.load_created_ms(tmp_path / "creation" / "markets.json")[A] == 1796083200123


def raw_file(path, tick, quantity, *, unavailable=False):
    when = tick * c.MINUTE
    cfg = dict(
        total_daily_rate=10,
        rewards_config=[],
        rewards_min_size=10,
        rewards_max_spread=10,
    )
    packets = [
        dict(type="start", minute=tick),
        dict(
            type="current",
            received_ms=when + 1000,
            configs=[dict(condition_id=cid, **cfg) for cid in (A, B, C)],
        ),
        dict(type="multi", markets=[], received_ms=when + 1200, page_rows=0),
    ]
    books = []
    for cid in (A, C):
        for token in ("1", "2"):
            books.append(
                dict(
                    market=cid,
                    asset_id=token,
                    tick_size="0.01",
                    bids=[["0.49", str(quantity)]],
                    asks=[["0.51", str(quantity)]],
                )
            )
    packets.extend(
        [
            dict(
                type="books",
                received_ms=when + 30000,
                books=[] if unavailable else books,
            ),
            dict(
                type="end",
                minute=tick,
                finished_ms=when + 55000,
                universe_closed=True,
                multi_closed=False,
            ),
        ]
    )
    raw = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in packets)
    path.write_bytes(zstandard.ZstdCompressor().compress(raw.encode()))


def test_partial_coverage_actual_elapsed_time_censoring_and_stable_first_hit(tmp_path):
    start = 100
    end = start + 6
    (tmp_path / "minutes").mkdir()
    (tmp_path / "creation").mkdir()
    created = datetime.fromtimestamp((start * c.MINUTE + 45000) / 1000, UTC).isoformat()
    before = datetime.fromtimestamp((start * c.MINUTE - 1) / 1000, UTC).isoformat()
    markets = {
        cid: c.market_metadata(gamma(cid, before if cid == C else created))
        for cid in (A, B, C)
    }
    write_json(tmp_path / "creation" / "markets.json", {"markets": markets})
    for i, size in enumerate([200, 10, None, 15, 150, 500]):
        if size is None:
            continue
        tick = start + i
        src = tmp_path / "minutes" / f"{tick}.jsonl.zst"
        raw_file(src, tick, size)
    sealed = [start + i for i in (0, 1, 3, 4, 5)]
    (tmp_path / "coverage.jsonl").write_text(
        "".join(
            json.dumps(dict(minute=i, universe_closed=True, multi_closed=False)) + "\n"
            for i in sealed
        )
    )
    pre = c.prepare(tmp_path, start, end)
    assert pre["born"] == 2 and pre["listed_or_configured"] == 3
    path = tmp_path / "minutes" / f"{start + 1}.jsonl.zst"
    subset = tmp_path / "test.zst"
    c.project_minute(path, subset, {A.encode(), B.encode()})
    assert observation(path, start + 1, {A: markets[A], B: markets[B]}) == observation(
        subset, start + 1, {A: markets[A], B: markets[B]}
    )
    r = c.measure(tmp_path, start, end)
    assert r["listing_minutes"] == dict(
        expected=6, receipt_minutes=5, current_complete=5, both_lists_complete=0
    )
    a = r["markets"][A]
    assert a["scored_minutes"] == 4 and a["unscored_minutes_since_creation"] == 2
    assert a["first_at_or_above"]["10"]["elapsed_ms"] == 165000
    assert a["first_at_or_above"]["10"]["elapsed_whole_minutes"] == 2
    assert (
        a["first_at_or_above"]["10"]["prior_last_below_ms"]
        == (start + 1) * c.MINUTE + 30000
    )
    assert a["first_at_or_above"]["10"]["missing_earlier_minutes"] == 2
    assert a["first_at_or_above"]["100"]["elapsed_ms"] == 225000
    assert (
        r["thresholds"]["10"]["hits"] == 1
        and r["thresholds"]["100"]["never_scored"] == 1
    )
    assert r["markets"][B]["first_at_or_above"] == {"10": None, "100": None}
    assert (
        load_json(tmp_path / "creation" / f"cohort-{start}-{end}.json")[
            "missing_creation_ids"
        ]
        == []
    )
