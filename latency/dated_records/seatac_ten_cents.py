"""Replay the Seattle ten-cent quote, 07:32–07:40 UTC, from sealed local evidence."""

from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from latency.rewards import trades
from .precipitation_window import c12_minute
from .seatac_cli_window import NS, five_seconds
from .seattle_cli_window import ROOT, prints_and_tops

START = int(datetime(2026, 12, 1, 7, 32, tzinfo=UTC).timestamp())
END = START + 8 * 60
PRICE = Decimal("0.10")


def intervals(states, predicate):
    """Return half-open runs. An unknown state breaks an observed run."""
    runs = []
    beginning = None
    for when, value in states:
        if predicate(value):
            if beginning is None:
                beginning = when
        elif beginning is not None:
            runs.append([beginning, when])
            beginning = None
    if beginning is not None:
        runs.append([beginning, END * NS])
    return runs


def public_minutes(cid, pair, no, start=START, end=END):
    tape = ROOT.parent / "rewards"
    summary, executions = [], []
    for minute in range(start // 60, end // 60):
        books = c12_minute(
            tape / "minutes" / f"{minute}.jsonl.zst",
            minute,
            {token: cid for token in pair},
        )
        direct = {b["token"]: b for b in books["books"]}
        no_book = direct.get(no)
        packed = trades.slot_path(tape, minute).read_bytes()
        slot = json.loads(zstandard.ZstdDecompressor().decompress(packed))
        listed = trades.market_tokens(tape, minute)
        if not (
            slot["complete"]
            and slot["minute"] == minute
            and slot["bracket_older_s"] < minute * 60
            and slot["bracket_latest_s"] >= (minute + 1) * 60
            and all(listed.get(token) == cid for token in pair)
        ):
            raise ValueError(f"incomplete trade coverage for minute {minute}")
        rows = [r for r in slot["rewarded_prints"] if r[1] == cid]
        if len(rows) != slot["counts"].get(cid, 0) or any(
            r[2] not in pair for r in rows
        ):
            raise ValueError("incomplete attribution to the subscribed pair")
        for second, _, token, side, price, size in rows:
            executions.append(
                dict(
                    second=second,
                    outcome=pair[token],
                    side=side,
                    price=price,
                    shares=size,
                )
            )
        summary.append(
            dict(
                minute=minute,
                book_file_sha256=books["sha256"],
                direct_book_outcomes=sorted(pair[t] for t in direct),
                book_faults=books["routing_or_depth_faults"],
                direct_no={
                    k: no_book[k]
                    for k in ("received_ms", "best_ask", "best_ask_shares")
                }
                if no_book
                else None,
                trade_file_sha256=sha256(packed).hexdigest(),
                trade_file_sealed_ms=slot["sealed_at_ms"],
                trade_bracket_seconds=[
                    slot["bracket_older_s"],
                    slot["bracket_latest_s"],
                ],
                pair_trades=len(rows),
            )
        )
    return summary, executions


def measure():
    previous = json.loads(
        Path(__file__).with_name("weather-0640-20261201.json").read_bytes()
    )["seattle"]
    cid, pair = previous["condition_id"], previous["subscribed_pair"]
    (no,) = [t for t, side in pair.items() if side == "NO"]
    # Include six seconds of warm-up to assess the very first minute on the fixed grid.
    ws = prints_and_tops(ROOT / "recorder", no, (START - 6) * NS, END * NS)
    depth = ws["mirrored_eligible_changes"]
    mirrored = []
    for event in depth:
        levels = event["eligible_mirrored_no_asks"]
        size = (
            dict(levels).get(str(PRICE.normalize()), "0")
            if levels is not None
            else None
        )
        at = max(START * NS, event["as_of_recv_ns"])
        if mirrored and mirrored[-1][0] == at:
            mirrored[-1][1] = size
        elif not mirrored or size != mirrored[-1][1]:
            mirrored.append([at, size])
    observations = [r for r in ws["direct_no_events"] if r["recv_ns"] >= START * NS]
    best = [
        (r["recv_ns"], Decimal(r["values"][1]))
        for r in observations
        if r["type"] == "b"
    ]
    sizes = [r for r in observations if r["type"] == "m"]
    visible = intervals(mirrored, lambda size: size is not None and Decimal(size) > 0)
    grid = []
    for second in range(START, END, 60):
        stable = five_seconds(depth, second * NS)
        grid.append([second, str(stable.get(PRICE, 0)) if stable is not None else None])
    minutes, public_trades = public_minutes(cid, pair, no)
    return dict(
        start_utc="2026-12-01T07:32:00Z",
        end_exclusive_utc="2026-12-01T07:40:00Z",
        condition_id=cid,
        tokens=pair,
        no_price=str(PRICE),
        size_basis="NO ask depth reconstructed from the YES bid at the complementary price; size checked independently in direct REST snapshots.",
        grid_rule="Minimum displayed size at the specified NO price throughout the five seconds through each UTC minute mark.",
        ws_segments=ws["segments"],
        ws_gaps=ws.get("depth_gaps", []),
        mirrored_size_transitions_ns=mirrored,
        mirrored_presence_ns=visible,
        mirrored_total_displayed_ns=sum(stop - start for start, stop in visible),
        mirrored_unknown_ns=intervals(mirrored, lambda v: v is None),
        direct_no_ws_best_ask_intervals_ns=intervals(best, lambda px: px == PRICE),
        direct_no_ws_sized_tops=sizes,
        direct_no_ws_prints=[r for r in observations if r["type"] == "t"],
        minute_grid_seconds_and_minimum_prior_5s_shares=grid,
        minutes=minutes,
        public_trades_both_tokens=public_trades,
        initial_paper_budget=previous["initial_paper_budget"],
    )


if __name__ == "__main__":
    print(json.dumps(measure(), ensure_ascii=False, indent=2))
