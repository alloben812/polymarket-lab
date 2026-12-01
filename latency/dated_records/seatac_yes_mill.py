"""Check the direct SeaTac YES offer at $0.001 from capture start through 13:20 UTC."""

from bisect import bisect_right
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from latency.rewards import trades

from .annual_coverage import digest, stamp
from .annual_signals import universe
from .recorder import Depth, S, entries, replay
from .precipitation_registry import bin_result
from .settlement_history import versions
from .seattle_clm_1131 import costs
from .seattle_cli_window import ROOT

STOP = 1796131200017898000  # Confirmed end of the 13:15 segment.
PRICE = Decimal("0.001")
ZERO = Decimal(0)
MINUTE = 60 * S
CLM = Path(__file__).with_name("seattle-clm-1131-20261201.json")


def grid(history, start_grid):
    times = [t for t, _ in history]
    ticks = []
    used = False
    prior_end = bisect_right(times, start_grid - MINUTE)
    missing = []
    for t in range(start_grid, STOP, MINUTE):
        end = bisect_right(times, t)
        if any(q == ZERO for _, q in history[prior_end:end]):
            used = False
        prior_end = end
        start = bisect_right(times, t - 5 * S) - 1
        window = [q for _, q in history[start:end]]
        if not window or None in window:
            missing.append(stamp(t))
            continue
        minimum = min(window)
        if minimum:
            ticks.append(
                dict(utc=stamp(t), stable_shares=str(minimum), fresh_take=not used)
            )
            used = True

    return ticks, missing


def receipt():
    clm = json.loads(CLM.read_bytes())
    leg = clm["sources"]["SEA"]
    start_grid = -(-leg["first_received_ns"] // MINUTE) * MINUTE
    home = ROOT / "recorder"
    histories = {PRICE: [], Decimal("0.002"): []}
    public_yes = []
    universes = {}
    session = footer = None
    depth = Depth()
    manifest = sha256()
    session_count = 0
    files = [
        p
        for p in sorted((home / "segments").glob("*.jsonl.zst"))
        if int(p.name.split(".")[0]) < STOP
    ]

    def record(t, asks):
        for p, history in histories.items():
            value = asks.get(p, ZERO) if asks is not None else None
            if not history or history[-1][1] != value:
                if history and t < history[-1][0]:
                    raise ValueError("reversed receive clock")
                history.append((t, value))

    def record_depth(t):
        levels = depth.levels()
        record(
            t,
            {
                Decimal(p): Decimal(q)
                for p, q in levels["asks"]
                if Decimal(p) in histories
            }
            if levels is not None
            else None,
        )

    for path in files:
        manifest.update((path.name + " " + digest(path) + "\n").encode())
        ended = False
        for tag, t, _, msg in entries(path):
            if tag == "header":
                key = msg["market_sha256"]
                if key not in universes:
                    universes[key] = universe(home, msg)
                u = universes[key]
                i = u.tokens[leg["yes_token"]]["i"]
                market = u.markets[u.market_index[i]]
                if (
                    market["condition_id"] != leg["condition_id"]
                    or market["tokens"][market["canonical"]] != leg["yes_token"]
                ):
                    raise ValueError("unexpected canonical token")
                continuing = msg["session"] == session
                if not continuing:
                    session_count += 1
                    if msg["checkpoints"]:
                        raise ValueError("carried book across a session boundary")
                elif footer not in (t, msg["last_confirmed_ns"]):
                    raise ValueError("missing sealed segment")
                carry = depth if continuing else None
                checkpoint = next((v for v in msg["checkpoints"] if v[0] == i), None)
                depth = Depth()
                if checkpoint:
                    _, venue, seen, top, bids, asks = checkpoint
                    depth = Depth([dict(bids), dict(asks)], venue, seen, top)
                if carry and (
                    carry.sides != depth.sides
                    or (depth.sides is not None and carry != depth)
                ):
                    raise ValueError("checkpoint disagrees with preceding replay")
                session = msg["session"]
                record_depth(t)
            elif tag == "frame":
                changed = False
                for row in msg:
                    if row[1] != i:
                        continue
                    if row[0] in ("d", "s"):
                        depth.apply(row, t)
                        changed = True
                    elif row[0] == "t" and Decimal(row[4]) == PRICE:
                        public_yes.append(
                            dict(
                                at=stamp(t), venue_ms=row[2], side=row[3], shares=row[5]
                            )
                        )
                if changed:
                    record_depth(t)
            elif tag == "end":
                ended = True
                footer = msg["confirmed_ns"]
                if msg["reason"] != "rotate":
                    record(footer + 1, None)
        if not ended:
            raise ValueError("unsealed input")
    if footer != STOP:
        raise ValueError("incomplete fixed window")

    history = histories[PRICE]
    first_observed, first_size = next(
        (t, x) for t, x in history if x is not None and x > 0
    )
    ticks, missing = grid(history, start_grid)
    second = Decimal("0.002")
    second_ticks, _ = grid(histories[second], start_grid)
    first_second = next(t for t, q in histories[second] if q)
    first_tick = ticks[0]["utc"]
    joint_fresh = {
        p: Decimal(row["stable_shares"])
        for p, rows in ((PRICE, ticks), (second, second_ticks))
        for row in rows
        if row["utc"] == first_tick and row["fresh_take"]
    }

    def best(t):
        book = replay(home, leg["yes_token"], t)
        if book["state"] != "observed" or book["mirror"]:
            raise ValueError("no preceding direct book")
        return book["asks"][0]

    before, first = best(first_observed - 1), best(first_observed)
    if Decimal(first[0]) != PRICE or Decimal(first[1]) != first_size:
        raise ValueError("level is not the direct best ask")
    listing = max(
        (
            r
            for r in versions(ROOT, "1283558", listing=True, changes_only=False)
            if r["received_ms"] * 10**6 <= STOP
        ),
        key=lambda r: r["received_ms"],
    )
    event = listing.pop("event")
    (leg_state,) = (
        m for m in event["markets"] if m["conditionId"] == leg["condition_id"]
    )
    listing.update(
        accepting=leg_state["acceptingOrders"],
        closed=leg_state["closed"],
        outcome=bin_result(leg_state),
    )
    tape = ROOT.parent / "rewards"
    public = []
    for minute in range(first_observed // MINUTE, STOP // MINUTE):
        packed = trades.slot_path(tape, minute).read_bytes()
        slot = json.loads(zstandard.ZstdDecompressor().decompress(packed))
        if not (
            slot["complete"]
            and slot["minute"] == minute
            and slot["bracket_older_s"]
            < minute * 60
            <= (minute + 1) * 60
            <= slot["bracket_latest_s"]
        ):
            raise ValueError("incomplete public trade minute")
        routed = trades.market_tokens(tape, minute)
        public.append(
            dict(
                minute=minute,
                sha256=sha256(packed).hexdigest(),
                condition_print_count=slot["counts"].get(leg["condition_id"], 0),
                routed_tokens=[
                    side
                    for side in ("yes", "no")
                    if routed.get(leg[side + "_token"]) == leg["condition_id"]
                ],
            )
        )
    return dict(
        from_utc=stamp(history[0][0]),
        sealed_to_utc=stamp(STOP),
        segments=len(files),
        first_segment=files[0].name,
        last_segment=files[-1].name,
        sessions=session_count,
        ordered_segment_hash=manifest.hexdigest(),
        clm_receipt_sha256=digest(CLM),
        condition_id=leg["condition_id"],
        direct_yes=leg["yes_token"],
        label_received=stamp(leg["first_received_ns"]),
        first_causal_tick=stamp(start_grid),
        gamma_list=listing,
        public_minutes=public,
        preceding_sized_best_yes=before,
        first_sized_best_yes=first,
        first_observed_at=stamp(first_observed),
        first_quantity=str(first_size),
        size_changes_since_first=[
            [stamp(t), str(q) if q is not None else None]
            for t, q in history
            if t >= first_observed
        ],
        ticks=ticks,
        adjacent_002=dict(
            first_observed_at=stamp(first_second),
            size_changes_since_first=[
                [stamp(t), str(q) if q is not None else None]
                for t, q in histories[second]
                if t >= first_second
            ],
            ticks=second_ticks,
        ),
        first_tick_two_levels=costs(joint_fresh),
        incomplete_five_second_windows=missing,
        first_fresh_level_cost=costs(
            {PRICE: Decimal(next(r["stable_shares"] for r in ticks if r["fresh_take"]))}
        ),
        yes_ws_trade_messages_at_price=public_yes,
        existing_illustrative_budget=clm["prior_no"]["total_usd"],
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
