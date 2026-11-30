import fcntl
import json

import pytest
import zstandard

from . import hourly_pool_share as h


def depth():
    return {490000: 20}, {510000: 10}, 10000


def observation(i, when=8000, rate=20, size=10, book=None):
    b = depth() if book is None else book
    return dict(
        cfgs={"multi": ((rate, size, 4), i * 60000 + 1000)},
        book=b,
        when=i * 60000 + when,
    )


def test_known_bound_c_minimum_and_empty_denominator():
    b = depth()
    quotes = h.quotes(b, 10, 4)
    assert quotes == {"best": (490000, 510000, True), "half": (480000, 520000, True)}
    values = h.score(b, (20, 10, 4), quotes)
    assert values["empty"] == 0
    assert values["best"] == pytest.approx(5.625 / (5.625 + 7.5))
    assert values["half"] == pytest.approx(2.5 / (2.5 + 7.5))
    wide = ({450000: 25}, {550000: 25}, 10000)
    values = h.score(wide, (20, 10, 4), h.quotes(wide, 10, 4))
    assert values == {"empty": 1, "half": 1.0}


def test_timing_config_and_gaps_are_not_zero():
    roster = {
        "a": dict(rate=20),
        "b": dict(rate=20),
        "c": dict(rate=40),
        "d": dict(rate=20),
    }
    i = 120
    end = {"multi_closed": True, "universe_closed": True}
    obs = {c: observation(i) for c in roster}
    bins, prev = h.measure(roster, obs, end, {}, i)
    assert bins["by_30s"]["metrics"]["half"][0] == 0
    assert bins["observed"]["metrics"]["half"][0] == 4
    obs = {c: observation(i + 1, when=30000) for c in roster}
    obs["a"]["when"] += 1
    obs["b"] = observation(i + 1, rate=8, size=15)
    obs["c"] = {"cfgs": {}}
    bins, _ = h.measure(roster, obs, end, prev, i + 1)
    before = bins["by_30s"]
    assert before["metrics"]["half"][0] == 1
    assert before["metrics"]["half"][4] == 1 << 3
    for reason in (
        "sample_after_cutoff",
        "rate_changed",
        "rate_below_20",
        "parameters_changed",
        "absent_closed_lists",
    ):
        assert before["counts"][reason] == 1
    assert bins["observed"]["metrics"]["empty"][0] == 3
    late = observation(i)
    late["cfgs"]["multi"] = ((20, 10, 4), i * 60000 + 31000)
    early, _ = h.measure({"a": {"rate": 20}}, {"a": late}, end, prev, i)
    assert early["by_30s"]["counts"]["no_config"] == 1
    assert early["observed"]["counts"]["no_config"] == 1


def test_count_market_once_and_distinct_denominators():
    bin1 = h.empty_bins()
    bin2 = h.empty_bins()
    h.record(bin1, {"empty": 1, "half": 1.0}, 20, 0)
    h.record(bin2, {"empty": 0, "best": 0.0, "half": 0.25}, 60, 0)
    h.record(bin2, {"empty": 0, "best": 0.5}, 20, 1)
    h.merge(bin1, bin2)
    group = dict(
        by_30s=bin1, observed=h.empty_bins(), recorded=7, listed=6, all_books=4
    )
    complete = h.render({60: group}, 2, 60, 120)[0]
    assert complete["window_state"] == "full_hour" and complete["recorded_minutes"] == 7
    assert complete["unrecorded_market_minutes"] == 106
    assert (
        complete["half_n"] == 2
        and complete["half_markets"] == 1
        and complete["best_markets"] == 2
    )
    assert complete["half_share"] == 0.625 and complete[
        "half_rate_weighted"
    ] == pytest.approx(35 / 80)
    assert complete["best_share"] == 0.25 and complete["empty_share"] == pytest.approx(
        1 / 3
    )


def seal(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows).encode()
    path.write_bytes(zstandard.ZstdCompressor().compress(raw))


def test_fixed_universe_priority_and_identical_repeats(tmp_path):
    i = h.ANCHOR

    def m(cid, rate):
        return dict(
            condition_id=cid,
            rewards_config=[
                dict(start_date="2026-11-30", end_date="2026-11-30", rate_per_day=rate)
            ],
            rewards_min_size=10,
            rewards_max_spread=4,
            tokens=[dict(token_id=cid + "y"), dict(token_id=cid + "n")],
        )

    c = [
        dict(
            condition_id=cid,
            total_daily_rate=40,
            rewards_min_size=10,
            rewards_max_spread=4,
        )
        for cid in ["a", "b", "c"]
    ]
    p = tmp_path / "test.zst"
    initial = [
        dict(type="current", received_ms=i * 60000, configs=c),
        dict(
            type="multi",
            received_ms=i * 60000,
            markets=[m("a", 35), m("a", 35), m("b", 19)],
        ),
    ]
    end = dict(type="end", minute=i, universe_closed=True, multi_closed=True)
    seal(p, initial + [end])
    doc = h.fixed_roster(p)
    assert list(doc["markets"]) == ["a", "c"]
    assert (
        doc["markets"]["a"]["rate"] == 35 and doc["markets"]["c"]["source"] == "current"
    )
    seal(p, initial + [{**end, "multi_closed": False}])
    with pytest.raises(ValueError, match="incomplete"):
        h.fixed_roster(p)
    initial[1]["markets"].append(m("a", 66))
    seal(p, initial + [end])
    with pytest.raises(ValueError, match="conflicting"):
        h.fixed_roster(p)


def test_busy_lock_and_mirror_gap(tmp_path):
    stage = tmp_path / "hourly_pool_share"
    stage.mkdir()
    with (stage / "writer.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert h.start_update(tmp_path) == {"stage": "already_running"}

    def book(b, a):
        return dict(bids=[[b, 20]], asks=[[a, 20]], tick_size=0.01)

    assert h.depth(book(0.49, 0.51), book(0.49, 0.51)) == (
        {490000: 20},
        {510000: 20},
        10000,
    )
    with pytest.raises(ValueError):
        h.depth(book(0.49, 0.51), book(0.48, 0.51))


def test_incremental_retained_anchor_and_minutes_without_raw(tmp_path, monkeypatch):
    start = h.ANCHOR
    monkeypatch.setattr(h, "START", start)
    monkeypatch.setattr(h, "exclusion_until", lambda *_args, **_kw: 0)
    for tick in (start, start + 1, start + 2):
        ts = tick * 60000
        market = dict(
            condition_id="a",
            rewards_config=[
                dict(start_date="2026-11-30", end_date="2026-11-30", rate_per_day=21)
            ],
            rewards_min_size=10,
            rewards_max_spread=4,
            tokens=[dict(token_id="yes"), dict(token_id="no")],
        )
        bs = [
            dict(
                market="a",
                asset_id=t,
                tick_size=0.01,
                bids=[[0.49, 20]],
                asks=[[0.51, 20]],
            )
            for t in ("yes", "no")
        ]
        seal(
            h.minute_path(tmp_path, tick),
            [
                dict(type="multi", received_ms=ts + 1000, markets=[market]),
                dict(type="books", received_ms=ts + 2000, books=bs),
                dict(
                    type="end",
                    minute=tick,
                    finished_ms=ts + 10000,
                    universe_closed=True,
                    multi_closed=True,
                    books_complete=True,
                ),
            ],
        )
    raw = h.minute_path(tmp_path, start)
    monkeypatch.setattr(h, "ROSTER_RECEIPT_SHA", h.digest_doc(h.fixed_roster(raw)))
    assert h.start_update(tmp_path, start + 3)["stage"] == "ready"
    out = tmp_path / "hourly_pool_share"
    expected = (out / "hourly.csv").read_bytes()
    state = json.loads((out / "status.json").read_bytes())
    for i in (start, start + 1, start + 2):
        h.minute_path(tmp_path, i).unlink()
    assert h.start_update(tmp_path, start + 3)["stage"] == "ready"
    assert (out / "hourly.csv").read_bytes() == expected
    assert h.start_update(tmp_path, start + 2)["as_of_utc"] == h.iso(start + 2)
    assert (out / "snapshots" / str(start + 2) / "hourly.csv").exists()
    assert (out / "hourly.csv").read_bytes() == expected
    with monkeypatch.context() as mp:
        mp.setattr(h, "method_key", lambda _: "new_method")
        assert (
            h.start_update(tmp_path, start + 3)["stage"] == "method_change_requires_raw"
        )
        assert (out / "hourly.csv").read_bytes() == expected
    minute = out / "minutes" / state["method_fingerprint"] / f"{start}.json"
    altered = json.loads(minute.read_bytes())
    altered["listing"] = False
    minute.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="receipt differs"):
        h.start_update(tmp_path, start + 3)
    assert (out / "hourly.csv").read_bytes() == expected
