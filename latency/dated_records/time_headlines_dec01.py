"""Replay the first two additions to the TIME headline cohort on December 1, 2026."""

import gzip
import json
from pathlib import Path

from .annual_coverage import digest, stamp
from .annual_signals import HEADLINES, universe
from .recorder import Depth, ROOT, entries
from .settlement_history import versions
from .spotify_continuity import groups
from .spotify_gap_0832 import CATALOG, audit_session

EVENT = "528018"
GAMMA = Path(__file__).with_name("time-headlines-dec01-gamma.json.gz")
HOME = ROOT / "recorder"
# Each set starts with the last segment under the previous subscription.
WINDOWS = {
    "7515369": (
        "01796160000013149000",
        "01796160254543564000",
        "01796160300028326000",
        "01796160600009951000",
    ),
    "7519519": (
        "01796169300041556000",
        "01796169561475626000",
        "01796169600010292000",
        "01796169900006380000",
    ),
}


def replay(market, segments, before_ids, after_ids):
    cid = market["conditionId"]
    tokens = json.loads(market["clobTokenIds"])
    outcomes = json.loads(market["outcomes"])
    assert outcomes == ["Yes", "No"] and after_ids - before_ids == {cid}
    files, subscribed, first_books, trades = {}, {}, {}, []
    prior = session = last_wire = first_after = None
    depth = Depth()
    for i, name in enumerate(segments):
        path = HOME / "segments" / (name + ".jsonl.zst")
        files[path.name] = digest(path)
        seal = None
        for kind, wall, _, row in entries(path):
            if kind == "header":
                scope = universe(HOME, row)
                membership = {m["condition_id"]: m for m in scope.markets}
                roster = {
                    c
                    for c, m in membership.items()
                    if m["event_slug"] == HEADLINES["time_poy"]
                }
                assert roster == (after_ids if i else before_ids)
                if i == 0:
                    prior = membership
                else:
                    assert membership[cid]["tokens"] == tokens
                    assert membership[cid]["outcomes"] == outcomes
                    assert membership[cid]["slug"] == market["slug"]
                    assert membership[cid]["canonical"] == 0
                    assert prior == {c: m for c, m in membership.items() if c != cid}
                    if i == 1:
                        session = row["session"]
                        assert session == wall and not row["checkpoints"]
                    else:
                        assert session == row["session"] and wall == last_wire
                    indices = {
                        scope.tokens[t]["i"]: s
                        for s, t in zip(outcomes, tokens, strict=True)
                    }
                continue
            if kind == "end":
                seal = row
            if i == 1 and first_after is None and kind in ("frame", "heartbeat"):
                first_after = wall
            if i and kind == "subscribe":
                for index in row:
                    if index in indices:
                        subscribed.setdefault(indices[index], wall)
            if i == 0 or kind != "frame":
                continue
            for update in row:
                tag, index = update[:2]
                side = indices.get(index)
                if side is None:
                    continue
                assert subscribed[side] <= wall
                if tag == "t":
                    trades.append(
                        dict(
                            utc=stamp(wall),
                            outcome=side,
                            trade_side=update[3],
                            price=update[4],
                            shares=update[5],
                        )
                    )
                elif tag in ("s", "d") and side == "Yes" and side not in first_books:
                    depth.apply(update, wall)
                    book = depth.levels()
                    if book is not None:
                        first_books[side] = [
                            stamp(wall),
                            next(iter(book["bids"]), None),
                            next(iter(book["asks"]), None),
                        ]
                elif tag == "m" and side == "No":
                    first_books.setdefault(side, [stamp(wall), *update[3:5]])
        assert seal and seal["reason"] == ("rotate" if i else "catalog_changed")
        last_wire = seal["confirmed_ns"]
        if i == 0:
            last_before = last_wire
    gaps = [json.loads(line) for line in (HOME / "gaps.jsonl").read_text().splitlines()]
    start, end = (r for r in gaps if r["since_ns"] == last_before)
    assert start["kind"] == "gap_start" and end["kind"] == "gap_end"
    assert start["reason"] == end["reason"] == "catalog_changed"
    assert start["planned"] and end["end_ns"] == first_after
    assert first_books.keys() == set(outcomes)
    return dict(
        name=market["groupItemTitle"],
        cid=cid,
        tokens=tokens,
        accepting_orders_since=market["acceptingOrdersTimestamp"],
        subscribed_before=len(prior),
        subscribed_after=len(membership),
        headline_before=len(before_ids),
        headline_after=len(after_ids),
        gap_last_utc=stamp(last_before),
        gap_detected_utc=stamp(start["detected_ns"]),
        new_session_utc=stamp(session),
        subscription_sent_utc={side: stamp(t) for side, t in subscribed.items()},
        gap_recovered_utc=stamp(first_after),
        gap_ns=first_after - last_before,
        first_direct_books=first_books,
        observed_through_utc=stamp(last_wire),
        trade_messages=trades,
        segment_sha256=files,
    )


def check():
    assert (
        digest(GAMMA)
        == "3239b8e2875370ed48b1e617d0db3f8f15b9b936b51d719b64f6ddeeb501c110"
    )
    pages = json.loads(gzip.decompress(GAMMA.read_bytes()))
    markets = {m["id"]: m for m in pages[0]["event"]["markets"]}
    final = set(pages[0]["event"]["condition_ids"])
    assert set(markets) == WINDOWS.keys() and len(final) == 49
    catalog_receipts = []
    for p in pages:
        e = p["event"]
        assert str(e["id"]) == EVENT and e["slug"] == HEADLINES["time_poy"]
        assert not e["closed"] and set(e["condition_ids"]) == final
        for m in e["markets"]:
            assert m["conditionId"] == markets[m["id"]]["conditionId"]
            assert m["clobTokenIds"] == markets[m["id"]]["clobTokenIds"]
            assert m["acceptingOrders"] and not m["closed"]
        catalog_receipts.append([stamp(p["received_ms"] * 10**6), p["response_sha256"]])
    when = (1796158383758, 1796165815284)
    history = {
        r["received_ms"]: r
        for r in versions(ROOT, EVENT, changes_only=False)
        if r["received_ms"] in when
    }
    rosters = [{m["conditionId"] for m in history[t]["event"]["markets"]} for t in when]
    rosters.append(final)
    results = {
        mid: replay(markets[mid], segments, rosters[i], rosters[i + 1])
        for i, (mid, segments) in enumerate(WINDOWS.items())
    }
    roster = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    restored = audit_session(WINDOWS["7519519"][1:], roster)
    starts = {
        cid: max(when, restored.first_no[cid])
        for cid, when in restored.known_since.items()
        if cid in restored.first_no
    }
    return dict(
        event_id=EVENT,
        spotify_at_cutoff=groups(roster, starts),
        direct_gamma_history=[
            [stamp(t * 10**6), history[t]["response_sha256"], len(rosters[i])]
            for i, t in enumerate(when)
        ],
        gamma_listings=catalog_receipts,
        markets=results,
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
