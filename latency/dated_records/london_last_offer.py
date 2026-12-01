"""Inspect observable London 50–60 mm YES depth around closure, without placing or simulating orders."""

from decimal import Decimal
from hashlib import sha256
import gzip
import json

from .annual_coverage import digest, stamp
from .annual_signals import universe
from .london_settlement_1849 import EID, PAGES
from .nyc_five_closures import ns_iso
from .precipitation_window import LIMIT
from .recorder import Depth, ROOT, entries, replay


HOME = ROOT / "recorder"
FIRST = "01796142300043613000.jsonl.zst"
LAST = "01796150700023978000.jsonl.zst"
END = ns_iso("2026-12-01T18:49:25Z")


def checked_winner(page):
    (event,) = [e for e in page["events"] if str(e["id"]) == EID]
    (winner,) = [
        m for m in event["markets"] if json.loads(m["outcomePrices"]) == ["1", "0"]
    ]
    if not (
        event["closed"]
        and winner["closed"]
        and winner["acceptingOrders"] is False
        and winner["groupItemTitle"] == "50-60mm"
        and json.loads(winner["outcomes"]) == ["Yes", "No"]
    ):
        raise ValueError("unexpected London ladder state")
    return (
        winner,
        min(ns_iso(m["closedTime"]) for m in event["markets"]),
        ns_iso(event["closedTime"]),
    )


def receipt():
    with gzip.open(PAGES) as source:
        pages = json.load(source)
    winner, first_close, event_close = checked_winner(pages["closed"])
    detail, _, detail_close = checked_winner(pages["detail"])
    if (
        winner["conditionId"] != detail["conditionId"]
        or winner["closedTime"] != detail["closedTime"]
        or event_close != detail_close
    ):
        raise ValueError("disagreeing official receipts")
    yes, no = json.loads(winner["clobTokenIds"])
    result_at = pages["closed"]["received_ms"] * 10**6
    reconfirmed = pages["detail"]["received_ms"] * 10**6
    if not first_close <= ns_iso(winner["closedTime"]) < result_at < reconfirmed < END:
        raise ValueError("invalid result timeline")
    files = sorted(
        p for p in (HOME / "segments").glob("*.jsonl.zst") if FIRST <= p.name <= LAST
    )
    if files[0].name != FIRST or files[-1].name != LAST:
        raise ValueError("missing boundary segment")
    catalogues = {}
    manifest = sha256()
    sessions = []
    gaps = []
    invalid = []
    last_offer = last_limit = next_after_offer = next_after_limit = None
    last_print = last_no_bid = last_addressed = None
    previous = None
    unknown_since = last_confirmed = start = None
    for path in files:
        manifest.update((path.name + " " + digest(path) + "\n").encode())
        footer = None
        for kind, at, _, payload in entries(path):
            if kind == "header":
                key = payload["market_sha256"]
                if key not in catalogues:
                    catalogues[key] = universe(HOME, payload)
                u = catalogues[key]
                y, n = (u.tokens[t]["i"] for t in (yes, no))
                market = u.markets[u.market_index[y]]
                if (
                    market["condition_id"] != winner["conditionId"]
                    or market["tokens"][market["canonical"]] != yes
                ):
                    raise ValueError("canonical depth is not the winning YES token")
                if (
                    sessions
                    and last_confirmed not in (at, payload["last_confirmed_ns"])
                    and payload["session"] == sessions[-1]
                ):
                    raise ValueError("non-contiguous recorder segment")
                if not sessions or payload["session"] != sessions[-1]:
                    sessions.append(payload["session"])
                depth = Depth()
                for i, venue, received, top, bids, asks in payload["checkpoints"]:
                    if i == y:
                        depth = Depth([dict(bids), dict(asks)], venue, received, top)
                        break
                if previous is not None and previous != depth:
                    raise ValueError("checkpoint differs from preceding sealed book")
                if start is None:
                    start = at
            elif kind == "end":
                footer = at
                last_confirmed = payload["confirmed_ns"]
                previous = depth if payload["reason"] == "rotate" else None
                if payload["reason"] != "rotate" and last_confirmed < END:
                    gaps.append(
                        dict(
                            last_confirmed=stamp(last_confirmed),
                            reason=payload["reason"],
                        )
                    )
                    if unknown_since is None:
                        unknown_since = last_confirmed + 1
                continue
            elif kind == "frame" and at <= END:
                changed = False
                if gaps and "resumed" not in gaps[-1]:
                    gaps[-1]["resumed"] = stamp(at)
                for row in payload:
                    tag, token = row[:2]
                    if token == y and tag in ("s", "d"):
                        depth.apply(row, at)
                        changed = True
                    if token == y and tag == "t":
                        last_print = dict(
                            received=stamp(at),
                            side=row[3],
                            price=row[4],
                            shares=row[5],
                            tx=row[7].get("transaction_hash"),
                            segment=path.name,
                        )
                    if token == n and tag == "m" and row[3] and Decimal(row[3][1]) > 0:
                        last_no_bid = dict(
                            received=stamp(at), bid=row[3], segment=path.name
                        )
                if not changed:
                    continue
                last_addressed = stamp(at)
            else:
                continue

            levels = depth.levels()
            if levels is None and unknown_since is None:
                unknown_since = at
            elif levels is not None and unknown_since is not None:
                invalid.append([stamp(unknown_since), stamp(at)])
                unknown_since = None
            if kind == "header":
                continue
            asks = None if levels is None else levels["asks"]
            available = [level for level in asks or () if Decimal(level[0]) <= LIMIT]
            marker = dict(received=stamp(at), segment=path.name)
            book_state = "depth_unknown" if asks is None else "valid_depth"
            if asks:
                last_offer = dict(
                    **marker,
                    best=asks[0],
                    shares_offered_total=str(sum(Decimal(q) for _, q in asks)),
                )
                next_after_offer = None
            elif last_offer and next_after_offer is None:
                next_after_offer = dict(**marker, state=book_state)
            if available:
                last_limit = dict(
                    **marker,
                    levels=available,
                    visible_cost_usd=str(
                        sum(Decimal(p) * Decimal(q) for p, q in available)
                    ),
                )
                next_after_limit = None
            elif last_limit and next_after_limit is None:
                next_after_limit = dict(**marker, state=book_state)
        if footer is None:
            raise ValueError("missing segment footer")
    if last_confirmed < END or unknown_since is not None:
        raise ValueError("right boundary unconfirmed")

    marks = {}
    for key, at in (
        ("first_basket_close", first_close),
        ("event_close", event_close),
        ("winner_close", ns_iso(winner["closedTime"])),
        ("first_local_result", result_at),
        ("direct_confirmation", reconfirmed),
    ):
        book = replay(HOME, yes, at)
        if book["state"] != "observed" or book["mirror"]:
            raise ValueError("missing canonical depth at named observation")
        marks[key] = dict(
            at=stamp(at),
            depth_received=stamp(book["book_updated_ns"]),
            best_bid=book["bids"][:1],
            asks=book["asks"],
        )
    return dict(
        cid=winner["conditionId"],
        yes_token=yes,
        market=winner["slug"],
        scope=dict(
            from_utc=stamp(start),
            through_utc=stamp(END),
            sealed_segments=len(files),
            first=FIRST,
            last=LAST,
            segments_sha256_ordered_names_and_digests=manifest.hexdigest(),
            sessions=len(sessions),
            wire_gaps=gaps,
            unknown_depth_intervals=invalid,
        ),
        frozen_gamma=dict(
            file=PAGES.name,
            sha256=digest(PAGES),
            accepting_orders=winner["acceptingOrders"],
            minimum_order_shares=winner["orderMinSize"],
        ),
        last_sized_yes_ask=last_offer,
        next_book=next_after_offer,
        limit=str(LIMIT),
        last_sized_yes_asks_at_or_below_limit=last_limit,
        next_book_after_limit=next_after_limit,
        last_direct_no_bid_with_size=last_no_bid,
        last_public_yes_print=last_print,
        last_addressed_yes_depth=last_addressed,
        observations=marks,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2))
