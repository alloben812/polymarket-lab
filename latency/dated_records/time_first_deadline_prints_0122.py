"""First recorded TIME deadline prints, their preceding direct books and public tape matches."""

import gzip
import json
from collections import Counter
from decimal import Decimal

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.quoter_account import print_receipt
from .annual_windows import quote_at_five
from .recorder import Depth
from .spotify_gap_0832 import HOME, digest, entries, path, stamp, universe
from .time_liquidity_0110 import DEADLINES, GAMMA, IDS

FILES = (
    "01796260175605288000",
    "01796260200007034000",
    "01796260500012405000",
    "01796260800010284000",
)


def report():
    assert (
        digest(DEADLINES)
        == "fb21e9bc85b509332145baf8593d713521505f5ce0557674d0a6c759613cd435"
    )
    assert (
        digest(GAMMA)
        == "3f6fd5ae78d53554c93b104ae35a7688062b7552e6d0bc7e12ea3337ab02ce98"
    )
    markets = json.loads(gzip.decompress(DEADLINES.read_bytes()))[0]["event"]["markets"]
    (headline,) = json.loads(gzip.decompress(GAMMA.read_bytes()))[0]["event"]["markets"]
    scope = {
        m["conditionId"]: m
        for m in [headline, *markets]
        if m is headline or m["id"] in IDS
    }
    results = []
    depths = {}
    no_top = {}
    prior_asks = {}
    counts = Counter()
    confirmed = None
    for n in FILES:
        for kind, wall, _, payload in entries(path(n)):
            if kind == "header":
                assert payload["session"] == int(FILES[0])
                assert (
                    confirmed is None
                    and wall == int(FILES[0])
                    and not payload["checkpoints"]
                ) or wall == confirmed
                u = universe(HOME, payload)
                indexes = {}
                for m in u.markets:
                    cid = m["condition_id"]
                    if cid in scope:
                        assert m["outcomes"] == ["Yes", "No"] and m[
                            "tokens"
                        ] == json.loads(scope[cid]["clobTokenIds"])
                        indexes.update(
                            {
                                u.tokens[t]["i"]: (cid, s, t)
                                for t, s in zip(m["tokens"], m["outcomes"], strict=True)
                            }
                        )
                assert len(indexes) == 8
            if kind == "end":
                assert payload["reason"] == "rotate"
                confirmed = payload["confirmed_ns"]
            if kind != "frame":
                continue
            # Compare against the last completed frame, before applying any same-frame updates.
            for update in payload:
                tag, i, venue = update[:3]
                if tag != "t" or i not in indexes:
                    continue
                cid, side, token = indexes[i]
                direction, price, shares, fee, ids = update[3:]
                tick = venue // 60000
                tape = print_receipt(DATA / "rewards", tick)
                assert tape["complete"]
                matches = [
                    r
                    for r in tape["rewarded_prints"]
                    if r[1:4] == [cid, token, direction]
                    and Decimal(str(r[4])) == Decimal(price)
                    and Decimal(str(r[5])) == Decimal(shares)
                    and abs(r[0] * 1000 - venue) < 1000
                ]
                (match,) = matches
                book = depths[cid]
                levels = book.levels()
                counts[cid] += 1
                results.append(
                    dict(
                        name=scope[cid]["groupItemTitle"],
                        id=scope[cid]["id"],
                        cid=cid,
                        outcome=side,
                        token=token,
                        direction=direction,
                        price=price,
                        shares=shares,
                        fee_rate_bps=fee,
                        tx_sha256=ids["transaction_hash"],
                        received=stamp(wall),
                        venue=stamp(venue * 10**6),
                        receive_minus_venue_ns=wall - venue * 10**6,
                        previous_yes=dict(
                            received=stamp(book.last_ns),
                            bid=levels["bids"][0],
                            ask=levels["asks"][0],
                            usd_under_limit=quote_at_five(book)["displayed_usd"],
                        ),
                        previous_no=no_top[cid],
                        previous_matching_no_ask=prior_asks.get((cid, price)),
                        other_source_seconds=stamp(match[0] * 10**9),
                        other_source_minus_venue_ms=match[0] * 1000 - venue,
                        other_source_sealed=stamp(tape["sealed_at_ms"] * 10**6),
                    )
                )
            for update in payload:
                tag, i, venue = update[:3]
                if i not in indexes:
                    continue
                cid, side, _ = indexes[i]
                if side == "Yes" and tag in ("s", "d"):
                    depths.setdefault(cid, Depth()).apply(update, wall)
                if side == "No" and tag in ("m", "b"):
                    bid, ask = update[3:5]
                    if tag == "b":
                        bid, ask = [bid, None], [ask, None]
                    q = dict(
                        received=stamp(wall),
                        venue=stamp(venue * 10**6),
                        bid=bid,
                        ask=ask,
                    )
                    no_top[cid] = q
                    if ask:
                        prior_asks[cid, ask[0]] = q
    assert confirmed == 1796261100014047000 and len(results) == 2 and len(counts) == 2
    return dict(
        trades=results,
        counts={m["groupItemTitle"]: counts[c] for c, m in scope.items()},
        through=stamp(confirmed),
        segment_sha256={n: digest(path(n)) for n in FILES},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
