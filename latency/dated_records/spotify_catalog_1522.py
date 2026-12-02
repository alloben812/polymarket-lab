"""Reconcile Spotify's December 2 15:22 UTC subscription change with direct Gamma receipts."""

from collections import Counter
from itertools import takewhile
import gzip
import json

from .catalog import market
from .recorder import Depth, Ledger
from .settlement_history import versions
from .spotify_gap_0832 import CATALOG, HOME, digest, entries, path, stamp, universe
from .spotify_gap_1310 import book_groups

OLD = "01796224800012885000"
NEW = "01796224970376105000"
CATALOG_MS = 1796224966246
LISTING = CATALOG.with_name("spotify-list-1520-20261202.json.gz")
BAD_BUNNY = "0x938e6a0a011f9534ffd2d86c65dde3aeb7c66ad06cee29ead70b832179c3b6de"


def gamma(roster):
    receipts, rows = {}, {}
    for eid in sorted({m["event_id"] for m in roster.values()}):
        history = versions(HOME.parent, eid, changes_only=False)
        prior, current = list(takewhile(lambda v: v["received_ms"] <= CATALOG_MS, history))[-2:]
        previous = {m["conditionId"]: m for m in prior["event"]["markets"]}
        receipts[eid] = {}
        for label, v in (("previous", prior), ("current", current)):
            receipts[eid][label] = {k: v[k] for k in ("received_ms", "response_sha256", "state_sha256")}
        for m in current["event"]["markets"]:
            cid = m["conditionId"]
            row = market(current["event"], m, "spotify_wrapped", current["received_ms"])
            assert (row["event_id"], row["role"], row["outcomes"], row["tokens"]) == tuple(
                roster[cid][k] for k in ("event_id", "role", "outcomes", "tokens")
            )
            assert previous[cid]["closed"] is False and not prior["event"]["closed"]
            assert cid not in rows
            rows[cid] = dict(row, uma=m.get("umaResolutionStatus"), prices=m.get("outcomePrices"))
    assert rows.keys() == roster.keys()
    return rows, receipts


def compare_listing(rows):
    assert digest(LISTING) == "c7f1edb0c13f0ece46cc831f0bab0091ce1ee997b160fe15686d87251dbf6737"
    page = json.loads(gzip.decompress(LISTING.read_bytes()))
    result = {}
    for e in page["events"]:
        current = {c for c, m in rows.items() if m["event_id"] == e["id"]}
        assert current == {m["conditionId"] for m in e["markets"]}
        earlier = {m["conditionId"] for m in e["markets"] if m["closed"]}
        later = {c for c in current if rows[c]["closed"]}
        assert earlier <= later
        for m in e["markets"]:
            if rows[m["conditionId"]]["role"] == "headline":
                assert m["umaResolutionStatus"] == rows[m["conditionId"]]["uma"] == "resolved"
                assert m["closed"] is False and m["closedTime"] is None
            if m["conditionId"] in earlier:
                cid = m["conditionId"]
                assert m["outcomes"] == json.dumps(rows[cid]["outcomes"])
                assert m["outcomePrices"] == rows[cid]["prices"]
            if m["conditionId"] == BAD_BUNNY:
                assert m["closed"] is False and m["umaResolutionStatus"] == "resolved"
                assert m["outcomePrices"] == rows[BAD_BUNNY]["prices"]
        result[e["id"]] = dict(markets=len(current), list_closed=len(earlier), direct_closed=len(later))
    return dict(received_ms=page["received_ms"], response_sha256=page["response_sha256"], events=result)


def old_books(u, header, subset):
    ledger = Ledger(u)
    ledger.depths = {
        i: Depth([dict(bids), dict(asks)], ts, at, top)
        for i, ts, at, top, bids, asks in header["checkpoints"]
    }
    ledger.mirror = {int(i): obs for i, obs in header["mirror"].items()}
    for kind, wall, _, payload in entries(path(OLD)):
        if kind == "frame":
            ledger.ingest(wall, payload)
        elif kind == "end":
            assert payload["reason"] == "catalog_changed"
            cutoff = payload["confirmed_ns"]
    known = {}
    for cid, m in subset.items():
        yes, no = (u.tokens[m["tokens"][m["outcomes"].index(side)]]["i"] for side in ("Yes", "No"))
        book = ledger.depths.get(yes)
        direct = ledger.mirror.get(no, {}).get("m")
        if book is None or book.levels() is None or direct is None:
            continue
        y = book.levels()
        known[cid] = dict(
            yes_last=stamp(book.last_ns), yes_bid=y["bids"][:1], yes_ask=y["asks"][:1],
            no_last=stamp(direct[0]), no_bid=direct[2], no_ask=direct[3],
        )
    return cutoff, known


def receipt():
    roster = {m["condition_id"]: m for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
              if m["family"] == "spotify_wrapped"}
    old, new = (next(entries(path(name)))[3] for name in (OLD, NEW))
    before, after = (universe(HOME, h) for h in (old, new))
    b, a = ({m["condition_id"]: m for m in u.markets} for u in (before, after))
    removed = b.keys() - a.keys()
    assert not (a.keys() - b.keys()) and all(a[c] == b[c] for c in a)
    assert removed <= roster.keys() <= b.keys() and all(roster[c]["role"] == "side" for c in removed)
    rows, sources = gamma(roster)
    assert removed == {c for c, m in rows.items() if not m["recordable"]}
    cutoff, known = old_books(before, old, roster)
    gaps = [g for g in map(json.loads, (HOME / "gaps.jsonl").read_bytes().splitlines()) if g["since_ns"] == cutoff]
    start, end = gaps
    fresh = book_groups(NEW, {c: m for c, m in roster.items() if c in a})
    assert start["planned"] and start["kind"] == "gap_start" and end["kind"] == "gap_end"
    assert start["reason"] == end["reason"] == "catalog_changed" and stamp(end["end_ns"]) == fresh["first_wire"]
    winners = []
    for c in sorted(removed):
        m = rows[c]
        if m["closed_winner"] != "Yes":
            continue
        winners.append(dict(
            cid=c, market=m["market_id"], event=m["event_id"], name=m["group_item_title"],
            closed_time=m["closed_time"], observed=stamp(m["observed_ms"] * 10**6),
            last_pre_gap_pair=known.get(c),
        ))
    missing = [dict(cid=c, market=rows[c]["market_id"], event=rows[c]["event_id"],
                    name=rows[c]["group_item_title"], market_closed=rows[c]["closed"],
                    event_closed=rows[c]["event_closed"], uma=rows[c]["uma"])
               for c in sorted(removed) if rows[c]["closed_winner"] is None]
    totals = {}
    for label, ids in (("all", roster.keys()), ("removed", removed), ("subscribed_after", roster.keys() & a.keys())):
        totals[label] = dict(
            roles=Counter(rows[c]["role"] for c in ids),
            sealed_binary_outcomes=Counter(rows[c]["closed_winner"] or "unconfirmed" for c in ids),
            pairs_at_old_footer=Counter(rows[c]["role"] for c in ids & known.keys()),
        )
    headline = [m for m in rows.values() if m["role"] == "headline"]
    candidate = rows[BAD_BUNNY]
    return dict(
        cutoff=stamp(cutoff), detected=stamp(start["detected_ns"]), gap_ns=end["end_ns"]-cutoff,
        subscription=[len(b), len(a)], source_receipts=sources, groups=totals,
        winners=winners, withdrawn_without_binary_outcome=missing, earlier_open_list=compare_listing(rows),
        headline_uma=Counter(m["uma"] for m in headline),
        headline_candidate={k: candidate[k] for k in ("group_item_title", "uma", "closed", "closed_time", "prices", "closed_winner")},
        new_first_seal=fresh, universes=[before.digest, after.digest],
        sha256={p.name: digest(p) for p in (CATALOG, LISTING, path(OLD), path(NEW))},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, ensure_ascii=False))
