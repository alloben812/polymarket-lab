"""Reconstruct the two receipt-clock quotes and all trade messages of eight settled YES legs."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .annual_signals import universe
from .annual_windows import quote_at_five
from .recorder import Depth, ROOT, S, entries
from .recorder_budget import CASH, LIMIT, sweep
from .spotify_settlement_1725 import gamma_catalog

HERE = Path(__file__).resolve().parent
WINDOW = HERE / "annual-window-0105-20261201.json"
DIRECT_SHA = "69a2ea6198f23e923959224e63b63c59b1ad9e7aa404c2029b14e96c41255eb7"
WINDOW_SHA = "c9ef316e0584458312b2ab2d5596bba2a4733b54c896ddfcc1dac23e30fa9799"


def fixed(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"unexpected SHA-256 for {path.name}")
    return data


def winners(anchor):
    _, markets, events, _, _ = gamma_catalog()
    titles = {e["event_id"]: e["title"] for e in events}
    assert markets[anchor["cid"]]["closed_winner"] == "Yes"
    side_ids = {m["event_id"] for m in markets.values() if m["role"] == "side"}
    selected = {}
    for cid, market in markets.items():
        if market["role"] != "side" or market["closed_winner"] != "Yes":
            continue
        event_id = market["event_id"]
        selected[cid] = dict(
            event_id=event_id,
            event=titles[event_id],
            winner=market["group_item_title"],
            market_id=market["market_id"],
            tokens=dict(zip(market["outcomes"], market["tokens"], strict=True)),
        )
    won_ids = {r["event_id"] for r in selected.values()}
    assert len(won_ids) == len(selected) == 8 and len(side_ids) == 11
    return selected, sorted(side_ids - won_ids)


def snapshot(depth):
    quote = quote_at_five(depth)
    levels = depth.levels()
    if levels is None:
        return quote
    parts = sweep(1, levels["asks"])
    return dict(
        quote,
        best_bid=next(iter(levels["bids"]), None),
        displayed_budget_cost=str(sum((cost for _, cost, _ in parts), Decimal(0))),
        displayed_budget_shares=str(sum((size for _, _, size in parts), Decimal(0))),
        displayed_sweep=[[str(x) for x in part] for part in parts],
    )


def replay_books(window, rows):
    anchor = window["anchor"]
    assert anchor["recv_ns"] == 1796084833387821000
    lo, hi = (anchor["recv_ns"] + delay * S for delay in (5, 35))
    assert not any(a <= hi and b >= lo for a, b in window["source_gaps_ns"])
    segment = next(
        r for r in window["files"] if r["start_ns"] <= lo <= hi <= r["end_ns"]
    )
    home = ROOT / "recorder"
    path = home / "segments" / segment["file"]
    fixed(path, segment["sha256"])
    depths = {cid: Depth() for cid in rows}
    for row in rows.values():
        row.update(trade_messages={"Yes": 0, "No": 0}, venue_window_messages=0)
    cuts = [(lo, "plus_5"), (hi, "plus_35")]
    checked_anchor = False
    for kind, wall, _, payload in entries(path):
        if kind == "header":
            scope = universe(home, payload)
            index = {}
            for cid, row in rows.items():
                for side, token in row["tokens"].items():
                    assert scope.tokens[token]["condition_id"] == cid
                    assert (token in scope.canonical) == (side == "Yes")
                    index[scope.tokens[token]["i"]] = cid, side
            assert len(index) == 2 * len(rows)
            anchor_i = scope.tokens[anchor["asset"]]["i"]
            for i, ts, at, top, bids, asks in payload["checkpoints"]:
                if i in index and index[i][1] == "Yes":
                    depths[index[i][0]] = Depth([dict(bids), dict(asks)], ts, at, top)
        if kind != "frame":
            continue
        while cuts and wall > cuts[0][0]:
            _, label = cuts.pop(0)
            for cid, row in rows.items():
                row[label] = snapshot(depths[cid])
        for event in payload:
            k, i, venue = event[:3]
            if wall == anchor["recv_ns"] and k == "t" and i == anchor_i:
                checked_anchor |= (venue, *event[3:6]) == (
                    anchor["venue_ms"],
                    anchor["side"],
                    anchor["price"],
                    anchor["size"],
                )
            if i not in index:
                continue
            cid, side = index[i]
            if side == "Yes" and k in ("s", "d") and wall <= hi:
                depths[cid].apply(event, wall)
            if k == "t":
                if lo <= wall <= hi:
                    rows[cid]["trade_messages"][side] += 1
                if (
                    venue is not None
                    and anchor["venue_ms"] + 5000 <= venue <= anchor["venue_ms"] + 35000
                ):
                    rows[cid]["venue_window_messages"] += 1

    assert checked_anchor and not cuts
    assert all(not any(row["trade_messages"].values()) for row in rows.values())
    return dict(
        window_sha256=WINDOW_SHA,
        anchor=anchor,
        plus_5_ns=lo,
        plus_35_ns=hi,
        segment=segment,
        budget_usd=str(CASH),
        limit=str(LIMIT),
        rows=rows,
        modeled_cost_usd=0,
        modeled_fees_usd=0,
        modeled_shares=0,
        modeled_net_settlement_usd=0,
        real_order_outcome=None,
    )


def receipt():
    window = json.loads(fixed(WINDOW, WINDOW_SHA))["windows"][0]
    rows, pending = winners(window["anchor"])
    return dict(
        replay_books(window, rows),
        catalog_ms=1796232325938,
        catalog_sha256=DIRECT_SHA,
        excluded_without_settled_yes=pending,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(receipt(), ensure_ascii=False, indent=2, sort_keys=True))
