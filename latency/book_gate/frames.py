"""Translate selected V3.1 Arrow rows to the same receipt-clock frames as NHL capture."""

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal


def token(raw):
    if raw is None:
        return None
    if not isinstance(raw, bytes) or len(raw) != 32:
        raise ValueError("expected a 32-byte archive asset")
    return str(int.from_bytes(raw, "big"))


def venue_ms(timestamp):
    if isinstance(timestamp, int):
        return timestamp
    if not isinstance(timestamp, datetime) or timestamp.utcoffset() is None:
        raise ValueError("timestamp must have a time zone")
    delta = timestamp - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1000 + delta.microseconds // 1000


def receive_key(row):
    """Tie on receive milliseconds: use provenance sequence, then unique ordinal."""
    return (
        venue_ms(row["timestamp"]) + row["recv_lag_ms"],
        row["sequence"],
        row["row_ordinal"],
    )


def canonical_asset(token_ids, bbo_counts):
    """Use the actual BBO counts for this market and hour; abstain on ambiguity."""
    if len(token_ids) != 2 or len(set(token_ids)) != 2:
        raise ValueError("expected two distinct market tokens")
    counts = Counter(bbo_counts)
    if counts[token_ids[0]] == counts[token_ids[1]]:
        raise ValueError("canonical token is ambiguous or there are no quotes")
    return max(token_ids, key=lambda item: counts[item])


def number(value):
    if not isinstance(value, (str, int, Decimal)):
        raise ValueError("archive prices and sizes must be exact decimals")
    return str(value)


def frame(row, canonical):
    """Single-market rows only; non-canonical trades remain available for mirroring."""
    kind = row["event_type"]
    raw = token(row.get("asset_id"))
    clock = receive_key(row)[0]
    ns = clock * 1_000_000
    if kind == "market_resolved":
        if row.get("winning_asset_id") is None:
            raise ValueError(
                "market resolved with unknown winner; adjudicate before replay"
            )
        return {
            "kind": "frame",
            "received_ns": ns,
            "payload": {
                "event_type": kind,
                "timestamp": str(venue_ms(row["timestamp"])),
                "winning_asset_id": token(row["winning_asset_id"]),
                "winning_outcome": row.get("winning_outcome"),
            },
        }
    if kind not in {"book", "price_change", "best_bid_ask", "last_trade_price"}:
        return None
    if raw != canonical and kind != "last_trade_price":
        return None
    msg = {
        "event_type": kind,
        "timestamp": str(venue_ms(row["timestamp"])),
        "asset_id": raw,
    }
    if kind == "book":
        for side in ("bids", "asks"):
            if row[side] is None:
                raise ValueError("a book snapshot must contain both arrays")
            msg[side] = [
                {"price": number(x["price"]), "size": number(x["size"])}
                for x in row[side]
            ]
    elif kind == "best_bid_ask":
        msg.update(best_bid=number(row["best_bid"]), best_ask=number(row["best_ask"]))
    elif kind == "price_change":
        change = {
            "asset_id": raw,
            "price": number(row["price"]),
            "size": number(row["size"]),
            "side": row["side"],
        }
        for name in ("best_bid", "best_ask"):
            if row[name] is not None:
                change[name] = number(row[name])
        msg["price_changes"] = [change]
    else:
        msg.update(
            price=number(row["price"]), size=number(row["size"]), side=row["side"]
        )
    return {"kind": "frame", "received_ns": ns, "payload": msg}


def frames(rows, condition, canonical):
    """Rows of one market, pre-sorted by receive_key; no raw writes or look-ahead seed."""
    prev = None
    for row in rows:
        if row["market"] != condition:
            raise ValueError("mixed market stream")
        key = receive_key(row)
        if prev is not None and key <= prev:
            raise ValueError("duplicate row or unordered receive stream")
        prev = key
        msg = frame(row, canonical)
        if msg is not None:
            yield msg


def replay_selected_market(meta, rows, condition, bbo_counts):
    """Run the same NHL rule after a complete market-hour extraction.

    Include any needed warm-up and follow-on rows in the ordered iterator.
    The caller must check hour boundaries and unsettled valuations explicitly.
    """
    from latency.nhl.replay import replay_game

    asset, other = meta["tokens"]
    picked = canonical_asset([asset, other], bbo_counts)
    ordered = [picked, other if picked == asset else asset]
    return replay_game(dict(meta, tokens=ordered), frames(rows, condition, picked))
