"""Replay TIME's three added release deadlines on December 3, from sealed local files."""

from collections import Counter
from datetime import datetime
import gzip
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.tape_sweep import fetch

from . import MACRO_GUARD_SAFETY_SECONDS
from .annual_signals import HEADLINES
from .recorder import Depth, S
from .settlement_history import versions
from .spotify_gap_0832 import HOME, digest, entries, path, stamp, universe

EVENT = "1473732"
OLD = "01796258100032848000"
NEW = "01796258354480465000"
GAMMA = Path(__file__).with_name("time-release-dates-0039-gamma.json.gz")


def report():
    assert (
        digest(GAMMA)
        == "fb21e9bc85b509332145baf8593d713521505f5ce0557674d0a6c759613cd435"
    )
    listings = json.loads(gzip.decompress(GAMMA.read_bytes()))
    (prior,) = [
        v
        for v in versions(HOME.parent, EVENT, changes_only=False)
        if v["received_ms"] == 1796254566183
    ]
    original = {m["conditionId"] for m in prior["event"]["markets"]}
    event = listings[0]["event"]
    assert (
        event == listings[1]["event"]
        and str(event["id"]) == EVENT
        and not event["closed"]
    )
    rows = {r["conditionId"]: r for r in event["markets"]}
    new_ids = rows.keys() - original
    assert len(original) == 3 and len(rows) == 6
    old_scope, new_scope = [
        universe(HOME, next(entries(path(p)))[-1]) for p in (OLD, NEW)
    ]
    old, new = [
        {m["condition_id"]: m for m in u.markets} for u in (old_scope, new_scope)
    ]
    assert new_ids == new.keys() - old.keys() and old == {
        k: m for k, m in new.items() if k not in new_ids
    }
    assert {c for c, m in old.items() if m["event_slug"] == event["slug"]} == original
    assert {
        c for c, m in new.items() if m["event_slug"] == event["slug"]
    } == rows.keys()
    assert event["slug"] != HEADLINES["time_poy"]
    rules = rows[min(new_ids)]["description"]
    markets, indexes = {}, {}
    for cid in sorted(new_ids):
        m = rows[cid]
        assert m["active"] and m["acceptingOrders"] and not m["closed"]
        assert m["description"] == rules
        assert json.loads(m["outcomes"]) == new[cid]["outcomes"] == ["Yes", "No"]
        tokens = json.loads(m["clobTokenIds"])
        assert tokens == new[cid]["tokens"] and new[cid]["slug"] == m["slug"]
        for side, token in zip(new[cid]["outcomes"], tokens, strict=True):
            indexes[new_scope.tokens[token]["i"]] = cid, side
        end = datetime.fromisoformat(m["endDate"])
        local = end.astimezone(ZoneInfo("America/New_York"))
        assert local.strftime("%B %d").replace(" 0", " ") == m["groupItemTitle"] and (
            local.hour,
            local.minute,
        ) == (23, 59)
        markets[cid] = dict(
            label=m["groupItemTitle"],
            id=m["id"],
            accepting=m["acceptingOrdersTimestamp"],
            deadline_utc=m["endDate"],
            first_books={},
            subscribed={},
            updates=Counter(),
        )
    (old_seal,) = [r for k, _, _, r in entries(path(OLD)) if k == "end"]
    first_wire = None
    pair_starts = {}
    for kind, now, _, payload in entries(path(NEW)):
        if kind == "header":
            assert now == payload["session"] and not payload["checkpoints"]
        if kind in ("frame", "heartbeat") and first_wire is None:
            first_wire = now
        if kind == "subscribe":
            for index in payload:
                if index in indexes:
                    cid, side = indexes[index]
                    markets[cid]["subscribed"][side] = stamp(now)
        if kind == "frame":
            for update in payload:
                tag, index = update[:2]
                if index not in indexes:
                    continue
                cid, side = indexes[index]
                r = markets[cid]
                assert side in r["subscribed"]
                r["updates"][tag] += 1
                if tag == "s" and side == "Yes":
                    d = Depth()
                    d.apply(update, now)
                    q = d.levels()
                    top = [q["bids"][0], q["asks"][0]]
                elif tag == "m" and side == "No":
                    top = update[3:5]
                else:
                    continue
                r["first_books"].setdefault(
                    side, dict(utc=stamp(now), bid=top[0], ask=top[1])
                )
                if len(r["first_books"]) == 2:
                    pair_starts.setdefault(cid, now)
        if kind == "end":
            seal = payload
    assert old_seal["reason"] == "catalog_changed" and seal["reason"] == "rotate"
    before = old_seal["confirmed_ns"]
    gs, ge = [
        g
        for g in map(json.loads, (HOME / "gaps.jsonl").read_bytes().splitlines())
        if g["since_ns"] == before
    ]
    assert (
        gs["planned"]
        and gs["reason"] == ge["reason"] == "catalog_changed"
        and ge["end_ns"] == first_wire
    )
    assert pair_starts.keys() == new_ids
    release = min(t for t in fetch.RELEASES if t * S > first_wire)
    guard = int(release - fetch.BEFORE - MACRO_GUARD_SAFETY_SECONDS) * S
    for cid, r in markets.items():
        assert r["updates"] == {"s": 1, "m": 1}
        r["max_until_guard_ns"] = guard - pair_starts[cid]
    return dict(
        previous_direct=[stamp(prior["received_ms"] * 10**6), prior["response_sha256"]],
        listings=[
            [stamp(p["received_ms"] * 10**6), p["response_sha256"]] for p in listings
        ],
        rules=rules,
        markets=markets,
        time_counts=[
            sum(r["family"] == "time_poy" for r in scope.values())
            for scope in (old, new)
        ],
        headline_counts=[
            sum(r["event_slug"] == HEADLINES["time_poy"] for r in s.values())
            for s in (old, new)
        ],
        subscriptions=[len(old), len(new)],
        tokens=[len(old_scope.tokens), len(new_scope.tokens)],
        last_confirmed=stamp(before),
        gap_detected=stamp(gs["detected_ns"]),
        first_wire=stamp(first_wire),
        gap_ns=first_wire - before,
        sealed_through=stamp(seal["confirmed_ns"]),
        macro_pause_start=stamp(guard),
        macro_pause_end=stamp(int(release + fetch.AFTER) * S),
        universe_sha256=[old_scope.digest, new_scope.digest],
        inputs={s: digest(path(s)) for s in (OLD, NEW)},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
