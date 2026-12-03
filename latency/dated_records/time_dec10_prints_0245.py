"""Replay the first observed December 10 TIME deadline prints against direct YES books."""

import gzip
import hashlib
import json

from pmlab.fees import market_rate
from latency.book_gate.part_b_net import DATA, transfer_lock
from .annual_windows import quote_at_five
from .recorder import Depth, S
from .spotify_gap_0832 import HOME, digest, entries, stamp, universe
from .time_liquidity_0110 import DEADLINES, GAMMA, IDS

START = 1796260800010284000  # 01:20, including the two prior NO trades
THROUGH = 1796266500029830000  # sealed through 02:55
TRADE_FILE = "01796265900026148000.jsonl.zst"
TRADE_FILE_SHA = "6004b80d74a09566dd79083a5c521cf2b4d226ae11952e477cc6725180c65703"


def book(depth):
    levels = depth.levels()
    return dict(
        received=stamp(depth.last_ns),
        venue_ms=depth.venue_ms,
        bid=levels["bids"][0],
        ask=levels["asks"][0],
        displayed_through_095=quote_at_five(depth)["displayed_usd"],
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
    deadlines = json.loads(gzip.decompress(DEADLINES.read_bytes()))[0]["event"][
        "markets"
    ]
    (headline,) = json.loads(gzip.decompress(GAMMA.read_bytes()))[0]["event"]["markets"]
    markets = {
        m["conditionId"]: m
        for m in [*deadlines, headline]
        if m["id"] in IDS or m is headline
    }
    target = next(m for m in markets.values() if m["id"] == "7549219")
    assert target["groupItemTitle"] == "December 10"
    assert market_rate(target) is None
    prior = []
    trades = []
    first_ns = plus_five = session = None
    price_book = Depth()
    confirmed = START
    manifest = []
    for source in sorted((HOME / "segments").glob("*.jsonl.zst")):
        if not START <= int(source.name.split(".")[0]) < THROUGH:
            continue
        sha = digest(source)
        manifest.append([source.name, sha])
        for kind, wall, _, payload in entries(source):
            if kind == "header":
                assert wall == confirmed
                if session is not None:
                    assert payload["session"] == session
                session = payload["session"]
                u = universe(HOME, payload)
                watched = {}
                for m in u.markets:
                    cid = m["condition_id"]
                    if cid in markets:
                        assert m["outcomes"] == ["Yes", "No"] and m[
                            "tokens"
                        ] == json.loads(markets[cid]["clobTokenIds"])
                        for token, outcome in zip(
                            m["tokens"], m["outcomes"], strict=True
                        ):
                            watched[u.tokens[token]["i"]] = (cid, outcome)
                assert len(watched) == 8
                if source.name == TRADE_FILE:
                    assert sha == TRADE_FILE_SHA
                    for i, v, last, top, bids, asks in payload["checkpoints"]:
                        if watched.get(i) == (target["conditionId"], "Yes"):
                            price_book = Depth([dict(bids), dict(asks)], v, last, top)
            if kind == "end":
                assert payload["reason"] == "rotate"
                confirmed = payload["confirmed_ns"]
            if kind not in ("frame", "heartbeat"):
                continue
            if first_ns and plus_five is None and wall > first_ns + 5 * S:
                plus_five = {"as_of": stamp(first_ns + 5 * S), **book(price_book)}
            if kind != "frame":
                continue
            for update in payload:
                tag, i, venue_ms = update[:3]
                if tag != "t" or i not in watched:
                    continue
                cid, outcome = watched[i]
                direction, price, size, fee, ids = update[3:]
                observed = dict(
                    market_id=markets[cid]["id"],
                    outcome=outcome,
                    received=stamp(wall),
                    venue_ms=venue_ms,
                    direction=direction,
                    price=price,
                    size=size,
                    fee_rate_bps=fee,
                    tx_sha256=ids["transaction_hash"],
                )
                if cid == target["conditionId"]:
                    assert source.name == TRADE_FILE and outcome == "Yes"
                    first_ns = first_ns or wall
                    trades.append({**observed, "previous_yes": book(price_book)})
                else:
                    prior.append(observed)
            # Only completed preceding frames are eligible for a trade's book.
            if source.name == TRADE_FILE:
                for update in payload:
                    if watched.get(update[1]) == (
                        target["conditionId"],
                        "Yes",
                    ) and update[0] in ("s", "d"):
                        price_book.apply(update, wall)
    assert confirmed == THROUGH and len(manifest) == 19
    assert [(r["market_id"], r["outcome"], r["size"]) for r in prior] == [
        ("7549218", "No", "20"),
        ("7549217", "No", "20"),
    ]
    assert [(r["direction"], r["price"], r["size"]) for r in trades] == [
        ("BUY", "0.86", s) for s in ("30", "10", "10")
    ]
    assert len({r["tx_sha256"] for r in prior + trades}) == 5
    return dict(
        market=target["conditionId"],
        yes_token=json.loads(target["clobTokenIds"])[0],
        prior=prior,
        trades=trades,
        plus_five=plus_five,
        through=stamp(confirmed),
        segment_count=len(manifest),
        manifest_sha256=hashlib.sha256(
            json.dumps(manifest, separators=(",", ":")).encode()
        ).hexdigest(),
        target_segment_sha256=TRADE_FILE_SHA,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
