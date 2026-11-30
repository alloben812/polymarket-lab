"""Compare only event content shared by both collectors, with no mirrored prices."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
import math

from latency.book_gate.frames import token, venue_ms

KINDS = {"book", "price_change", "last_trade_price", "best_bid_ask"}


def decimal(raw):
    if isinstance(raw, float) or raw is None:
        raise ValueError("expected exact numerical fields")
    value = Decimal(raw)
    if not value.is_finite():
        raise ValueError("non-finite numerical field")
    return str(value.normalize())


def quote(bid, ask):
    if bid is None or ask is None:
        return None
    return decimal(bid), decimal(ask)


@dataclass(frozen=True, slots=True)
class Event:
    token: str
    kind: str
    venue_ms: int
    receive_ns: int
    identity: tuple
    quote: tuple | None

    @property
    def key(self):
        return (self.token, self.kind, self.venue_ms, self.identity)


def event(kind, asset, stamp, ns, data):
    top = quote(data.get("best_bid"), data.get("best_ask"))
    if kind == "book":
        levels = []
        for side in ("bids", "asks"):
            vals = sorted((decimal(x["price"]), decimal(x["size"])) for x in data[side])
            levels.append(vals)
        identity = (
            sha256(json.dumps(levels, separators=(",", ":")).encode()).digest(),
        )
        bids, asks = (
            [Decimal(p) for p, size in side if Decimal(size) > 0] for side in levels
        )
        # An explicitly empty side is comparable to another empty side.
        top = (str(max(bids)) if bids else None, str(min(asks)) if asks else None)
    elif kind == "best_bid_ask":
        if top is None:
            raise ValueError("missing best bid or ask")
        identity = top
    elif kind in ("price_change", "last_trade_price"):
        side = data["side"]
        if side not in ("BUY", "SELL"):
            raise ValueError("unknown order side")
        identity = (side, decimal(data["price"]), decimal(data["size"]))
        if kind == "price_change":
            identity += (top,)
    else:
        raise ValueError(kind)
    return Event(asset, kind, stamp, ns, identity, top)


def mac_events(payload, ns, sample):
    for msg in payload if isinstance(payload, list) else [payload]:
        kind = msg.get("event_type")
        if (
            kind not in KINDS
            or msg.get("market", sample["condition_id"]) != sample["condition_id"]
        ):
            continue
        changes = msg["price_changes"] if kind == "price_change" else [msg]
        for part in changes:
            asset = part.get("asset_id", msg.get("asset_id"))
            if asset not in sample["tokens"]:
                continue
            stamp = int(msg["timestamp"])
            if sample["venue_start_ms"] <= stamp < sample["venue_end_ms"]:
                yield event(kind, asset, stamp, ns, part)


def archive_event(row, sample):
    asset = token(row["asset_id"])
    kind = row["event_type"]
    stamp = venue_ms(row["timestamp"])
    if (
        kind not in KINDS
        or asset not in sample["tokens"]
        or not sample["venue_start_ms"] <= stamp < sample["venue_end_ms"]
    ):
        return None
    if type(row["recv_lag_ms"]) is not int:
        raise ValueError("missing archive receive lag")
    return event(kind, asset, stamp, (stamp + row["recv_lag_ms"]) * 1_000_000, row)


def distribution(values):
    if not values:
        return {"n": 0}
    values.sort()
    # Nearest-rank quantile; keep negative values, ties and tails.
    return dict(
        n=len(values),
        **{
            name: round(values[max(0, math.ceil(p * len(values)) - 1)] / 1e6, 6)
            for name, p in (
                ("min", 0),
                ("p05", 0.05),
                ("p50", 0.5),
                ("p95", 0.95),
                ("max", 1),
            )
        },
    )


def compare(mac, archive):
    hits, quotes, counts = [], [], []
    for stream in (mac, archive):
        events = defaultdict(list)
        bbo = defaultdict(set)
        types = Counter()
        for e in stream:
            events[e.key].append(e.receive_ns)
            types[(e.token, e.kind)] += 1
            if e.quote is not None:
                bbo[(e.token, e.venue_ms)].add(e.quote)
        hits.append(events)
        quotes.append(bbo)
        counts.append(types)
    left, right = hits
    diffs, per_kind = [], defaultdict(list)
    paired = duplicate_pairs = 0
    for key in left.keys() & right.keys():
        n = min(len(left[key]), len(right[key]))
        paired += n
        if len(left[key]) == len(right[key]) == 1:
            delta = right[key][0] - left[key][0]
            diffs.append(delta)
            per_kind[key[1]].append(delta)
        else:
            duplicate_pairs += n
    a, b = quotes
    shared = a.keys() & b.keys()
    unambiguous = [k for k in shared if len(a[k]) == len(b[k]) == 1]
    equal = sum(a[k] == b[k] for k in unambiguous)
    total_mac, total_archive = [sum(c.values()) for c in counts]
    return dict(
        mac_events=total_mac,
        archive_events=total_archive,
        matched_occurrences=paired,
        unmatched_mac=total_mac - paired,
        unmatched_archive=total_archive - paired,
        duplicate_matched_occurrences_without_latency=duplicate_pairs,
        comparable_rows_by_token_and_type=[
            dict(token=t, kind=k, mac=counts[0][(t, k)], archive=counts[1][(t, k)])
            for t, k in sorted(counts[0].keys() | counts[1].keys())
        ],
        archive_minus_mac_ms=distribution(diffs),
        archive_minus_mac_by_type_ms={
            k: distribution(v) for k, v in sorted(per_kind.items())
        },
        best_quotes=dict(
            same_token_and_venue_ms=len(shared),
            ambiguous=len(shared) - len(unambiguous),
            comparable=len(unambiguous),
            equal=equal,
            match_fraction=equal / len(unambiguous) if unambiguous else None,
            mac_only_moments=len(a.keys() - b.keys()),
            archive_only_moments=len(b.keys() - a.keys()),
        ),
    )
