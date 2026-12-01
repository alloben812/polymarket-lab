"""Reconcile Seattle's 09:07 NO print and buyer-side quotes from sealed local files."""

from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import zlib

from .annual_signals import universe
from .precipitation_registry import bin_result
from .recorder import entries
from .seatac_cli_window import NS, five_seconds
from .seatac_ten_cents import public_minutes
from .seattle_cli_window import ROOT, prints_and_tops, readonly

START = int(datetime(2026, 12, 1, 9, 6, tzinfo=UTC).timestamp())
END = START + 180
PRIOR = Path(__file__).with_name("weather-0640-20261201.json")


def settlement(cid, cutoff=END):
    # The event-level detail history is append-only. Freeze the as-of bound.
    with closing(readonly(ROOT / "settlement-history.sqlite")) as cx:
        when, upstream, sha, compressed = cx.execute(
            """SELECT o.received_ms,o.response_sha256,o.state_sha256,s.content_zlib
               FROM observations o JOIN states s ON o.state_sha256=s.sha256
               WHERE event_id=? AND received_ms<=?
               ORDER BY received_ms DESC,response_sha256 DESC LIMIT 1""",
            ("1283558", cutoff * 1000),
        ).fetchone()
    raw = zlib.decompress(compressed)
    if sha256(raw).hexdigest() != sha:
        raise ValueError("archived Gamma event checksum mismatch")
    event = json.loads(raw)
    (leg,) = [m for m in event["markets"] if m["conditionId"] == cid]
    return dict(
        received_ms=when,
        response_sha256=upstream,
        state_sha256=sha,
        event_closed=event["closed"],
        market_closed=leg["closed"],
        outcome=bin_result(leg),
        open_legs=sum(m["closed"] is False for m in event["markets"]),
    )


def measure():
    previous = json.loads(PRIOR.read_bytes())["seattle"]
    cid = previous["condition_id"]
    pair = previous["subscribed_pair"]
    (no,) = [tid for tid, label in pair.items() if label == "NO"]
    home = ROOT / "recorder"
    # Six seconds before the first minute covers the whole five-second lookback.
    book = prints_and_tops(home, no, (START - 6) * NS, END * NS)
    if book.get("depth_gaps"):
        raise ValueError("book gap in selected window")
    (segment,) = book["segments"]
    public, trades = public_minutes(cid, pair, no, START, END)
    wire = []
    for typ, wall, _, payload in entries(home / "segments" / segment["file"]):
        if typ == "header":
            u = universe(home, payload)
            ids = {
                u.tokens[t]["i"]: side
                for t, side in pair.items()
                if u.tokens[t]["condition_id"] == cid
            }
            if len(ids) != 2:
                raise ValueError("incomplete two-token recording")
        if typ == "frame" and START * NS <= wall < END * NS:
            for tag, idx, venue, *args in payload:
                if tag == "t" and idx in ids:
                    side, price, size = args[:3]
                    wire.append(
                        dict(
                            recv_ns=wall,
                            venue_ms=venue,
                            outcome=ids[idx],
                            side=side,
                            price=price,
                            shares=size,
                        )
                    )
    (trade,) = wire
    (fill,) = trades
    if not (
        trade["side"] == fill["side"] == "SELL"
        and trade["outcome"] == fill["outcome"] == "NO"
        and Decimal(trade["price"]) == Decimal(str(fill["price"]))
        and Decimal(trade["shares"]) == Decimal(str(fill["shares"]))
        and abs(fill["second"] * 1000 - trade["venue_ms"]) <= 1000
    ):
        raise ValueError("WS and public fill differ")
    direct = [
        r
        for r in book["direct_no_events"]
        if r["type"] == "m" and r["recv_ns"] < trade["recv_ns"]
    ][-1]
    depth = book["mirrored_eligible_changes"]
    at_trade = next(
        r for r in reversed(depth) if r["as_of_recv_ns"] <= trade["recv_ns"]
    )
    best_at_trade = at_trade["eligible_mirrored_no_asks"][0]
    if best_at_trade != direct["values"][1]:
        raise ValueError("mirrored offer disagrees with last sized direct NO top")
    grid = []
    for second in range(START, END, 60):
        stable = five_seconds(depth, second * NS)
        if not stable:
            raise ValueError("unknown or empty stable offers")
        best = min(stable)
        grid.append(
            dict(
                second=second,
                best_5s_ask=str(best),
                shares=str(stable[best]),
                shares_at_trade_price=str(stable.get(Decimal(trade["price"]), 0)),
            )
        )
    return dict(
        condition_id=cid,
        tokens=pair,
        window_utc_seconds=[START, END],
        ws_segment=segment,
        ws_pair_trades=wire,
        public_minutes=public,
        public_pair_trades=trades,
        direct_no_sized_top_before_trade=direct,
        mirrored_best_no_offer_at_trade=best_at_trade,
        decision_grid=grid,
        prior_paper_budget=previous["initial_paper_budget"],
        prior_receipt_sha256=sha256(PRIOR.read_bytes()).hexdigest(),
        gamma=settlement(cid),
    )


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
