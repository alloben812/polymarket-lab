"""Check when the main Spotify event left the open list against the five-minute WS tape."""

from collections import Counter
import gzip
import json

from .recorder import Depth, Ledger
from .settlement_history import versions
from .spotify_catalog_1522 import BAD_BUNNY, CATALOG, HOME
from .spotify_gap_0832 import digest, entries, path, stamp, universe
from .spotify_open_list_1553 import FRESH as PREVIOUS

CURRENT = PREVIOUS.with_name("spotify-list-1623-20261202.json.gz")
SEGMENT = "01796228400015656000"
EVENT = "117784"


def restore(header):
    u = universe(HOME, header)
    ledger = Ledger(u)
    ledger.depths = {
        i: Depth([dict(b), dict(a)], ts, at, top)
        for i, ts, at, top, b, a in header["checkpoints"]
    }
    ledger.mirror = {int(i): obs for i, obs in header["mirror"].items()}
    return ledger


def book_summary(ledger, scope):
    valid = Counter()
    for cid, m in scope.items():
        yes, no = (ledger.universe.tokens[m["tokens"][m["outcomes"].index(s)]]["i"] for s in ("Yes", "No"))
        depth = ledger.depths.get(yes)
        pair = depth.levels() if depth else None
        direct = ledger.mirror.get(no, {}).get("m")
        if pair is not None and direct:
            valid["pairs"] += 1
            valid["yes_bid"] += bool(pair["bids"])
            valid["yes_ask"] += bool(pair["asks"])
            valid["two_sided_yes"] += bool(pair["bids"] and pair["asks"])
        if cid == BAD_BUNNY:
            candidate = dict(
                yes_utc=stamp(depth.last_ns) if depth else None,
                yes={k: v[:1] for k, v in pair.items()} if pair is not None else None,
                direct_no=dict(time=stamp(direct[0]), bid=direct[2], ask=direct[3]) if direct else None,
            )
    return dict(books=valid, candidate=candidate)


def wire(at, scope):
    data = {}
    counts = [Counter(), Counter()]
    for kind, wall, _, payload in entries(path(SEGMENT)):
        if kind == "header":
            ledger = restore(payload)
            u = ledger.universe
            ids = {m["condition_id"] for m in u.markets}
            assert scope.keys() <= ids
            spotify = {m["condition_id"] for m in u.markets if m["family"] == "spotify_wrapped"}
            idx = {u.tokens[t]["i"]: c for c, m in scope.items() for t in m["tokens"]}
            data.update(all_subscribed=len(ids), spotify_subscribed=len(spotify), headline_subscribed=len(scope),
                        universe_sha256=u.digest, segment_start=stamp(wall), at_start=book_summary(ledger, scope))
        if wall > at and "at_list_receipt" not in data:
            data["at_list_receipt"] = book_summary(ledger, scope)
        if kind == "frame":
            ledger.ingest(wall, payload)
            for tag, i, *_ in payload:
                if i in idx:
                    counts[wall > at][tag] += 1
        if kind == "end":
            assert payload["reason"] == "rotate" and int(SEGMENT) < at < payload["confirmed_ns"]
            data.update(cutoff=stamp(payload["confirmed_ns"]), at_cutoff=book_summary(ledger, scope))
    assert "at_cutoff" in data
    return dict(data, headline_messages_through_and_after_list=counts)


def displayed_levels(scope):
    names = ("01796227500015424000", "01796227800006245000", "01796228100004158000", SEGMENT)
    counts, all_empty_since, previous_cutoff, session = [], None, None, None
    for name in names:
        for kind, wall, _, row in entries(path(name)):
            if kind == "header":
                assert previous_cutoff is None or wall == previous_cutoff
                assert session is None or session == row["session"]
                session = row["session"]
                ledger = restore(row)
                idx = {ledger.universe.tokens[token]["i"] for m in scope.values() for token in m["tokens"]}
                counts.append({"start": stamp(wall), "books": book_summary(ledger, scope)["books"]})
            if kind == "frame" and any(e[1] in idx for e in row):
                ledger.ingest(wall, row)
                books = book_summary(ledger, scope)["books"]
                if books["pairs"] == 14 and not (books["yes_bid"] or books["yes_ask"]):
                    if all_empty_since is None:
                        all_empty_since = wall
                else:
                    all_empty_since = None
            if kind == "end":
                assert row["reason"] == "rotate"
                previous_cutoff = row["confirmed_ns"]
    return dict(segment_starts=counts, all_14_empty_since=stamp(all_empty_since), cutoff=stamp(previous_cutoff),
                sha256={path(n).name: digest(path(n)) for n in names})


def receipt():
    assert digest(PREVIOUS) == "552aaaab4fcabef28d587b10eed4f021e42f43d9c99c71873c404412203ce542"
    assert digest(CURRENT) == "7a61d00ae54c8c040e19238f2038313435dad1a1ab949d9089c70bb6878fdbe3"
    old, new = (json.loads(gzip.decompress(f.read_bytes())) for f in (PREVIOUS, CURRENT))
    assert old["request"] == new["request"]
    for page in (old, new):
        scan = page["completed_scan"]
        assert all(page[k] == v for k, v in scan["source"].items())
        assert scan["pages"] == 1 and scan["exhausted"] and page["next_cursor"] is None
    assert set(old["event_ids"]) - {EVENT} == set(new["event_ids"])
    assert EVENT not in new["event_ids"]
    scope = {m["condition_id"]: m for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
             if m["family"] == "spotify_wrapped" and m["role"] == "headline"}
    before = {e["id"]: e for e in old["events"]}
    after = {e["id"]: e for e in new["events"]}
    assert before.keys() - {EVENT} == after.keys()
    assert before[EVENT]["closed"] is False
    previous = {m["conditionId"]: m for m in before[EVENT]["markets"]}
    assert previous.keys() == scope.keys() and not any(m["closed"] for m in previous.values())
    prev_candidate = previous[BAD_BUNNY]
    assert prev_candidate["closedTime"] is None and prev_candidate["umaResolutionStatus"] == "resolved"
    assert json.loads(prev_candidate["outcomePrices"]) == ["0.9995", "0.0005"]
    unchanged_outcomes = Counter()
    for eid, group in after.items():
        prior = {m["conditionId"]: m for m in before[eid]["markets"]}
        assert set(prior) == {m["conditionId"] for m in group["markets"]}
        for m in group["markets"]:
            prev = prior[m["conditionId"]]
            assert m["closed"] == prev["closed"] and m["outcomes"] == prev["outcomes"]
            if m["closed"]:
                assert m["outcomePrices"] == prev["outcomePrices"] and json.loads(m["outcomePrices"]) == ["0", "1"]
            unchanged_outcomes["confirmed_no" if m["closed"] else "unconfirmed"] += 1
    direct = next(v for v in reversed(list(versions(HOME.parent, EVENT, changes_only=False)))
                  if v["received_ms"] <= new["received_ms"])
    r = {m["conditionId"]: m for m in direct["event"]["markets"]}
    assert r.keys() == scope.keys() and all(not m["closed"] for m in r.values())
    candidate = r[BAD_BUNNY]
    return dict(
        upstream=[p["completed_scan"]["source"] for p in (old, new)],
        scoped_events=[len(before), len(after)], unchanged_outcomes=unchanged_outcomes,
        last_direct={k: direct[k] for k in ("received_ms", "response_sha256", "state_sha256")},
        candidate={k: candidate.get(k) for k in ("groupItemTitle", "closed", "closedTime", "outcomePrices", "umaResolutionStatus")},
        tape=wire(new["received_ms"] * 10**6, scope), displayed_levels=displayed_levels(scope),
        sha256={p.name: digest(p) for p in (PREVIOUS, CURRENT, CATALOG, path(SEGMENT))},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, ensure_ascii=False))
