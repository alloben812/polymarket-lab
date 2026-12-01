"""Reconcile the two 09:26 Seattle bulletins and the observed six-cent NO offer."""

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
import zstandard

from latency.rewards import trades

from .annual_signals import universe
from .recorder import entries
from .seatac_cli_window import NS, five_seconds
from .seatac_sell_0907 import PRIOR, settlement
from .seatac_ten_cents import public_minutes
from .seattle_cli_window import (
    ROOT,
    REGISTRY,
    evidence_at,
    prints_and_tops,
    publications,
)

PRODUCT = "202612010926-KSEW-CDUS46-CLISEW"
START = int(datetime(2026, 12, 1, 9, 25, tzinfo=UTC).timestamp())
END = START + 15 * 60
PRICE = Decimal("0.06")


def public_evidence(cid, pair, no):
    root = ROOT.parent / "rewards"
    minutes, rows = [], []
    for tick in range(START // 60, END // 60):
        routing = trades.market_tokens(root, tick)
        if all(routing.get(t) == cid for t in pair):
            summary, observed = public_minutes(
                cid, pair, no, tick * 60, (tick + 1) * 60
            )
            minutes.extend(summary)
            rows.extend(observed)
            continue
        book = root / "minutes" / f"{tick}.jsonl.zst"
        raw = trades.slot_path(root, tick).read_bytes()
        slot = json.loads(zstandard.ZstdDecompressor().decompress(raw))
        if not (
            slot["minute"] == tick
            and slot["complete"]
            and slot["bracket_older_s"] < tick * 60
            and slot["bracket_latest_s"] >= (tick + 1) * 60
        ):
            raise ValueError("public global tape incomplete")
        minutes.append(
            dict(
                minute=tick,
                coverage="token_pair_unverified",
                pair_trades=None,
                token_outcomes_routed=sorted(
                    pair[t] for t in pair if routing.get(t) == cid
                ),
                reported_condition_count=slot["counts"].get(cid, 0),
                unresolved_other_rows=slot["unresolved_other_rows"],
                trade_file_sha256=sha256(raw).hexdigest(),
                book_file_sha256=sha256(book.read_bytes()).hexdigest(),
                trade_bracket_seconds=[
                    slot["bracket_older_s"],
                    slot["bracket_latest_s"],
                ],
            )
        )
    return minutes, rows


def measure():
    weather = json.loads(PRIOR.read_bytes())["seattle"]
    cid, pair = weather["condition_id"], weather["subscribed_pair"]
    no = next(t for t, side in pair.items() if side == "NO")
    event = next(
        e for e in json.loads(REGISTRY.read_bytes())["events"] if e["city"] == "Seattle"
    )
    src, received = publications(event["markets"], PRODUCT)
    airport, airport_read = publications(
        event["markets"], "202612010926-KSEW-CDUS46-CLISEA"
    )
    history = src["history"]
    previous, new = [
        Decimal(row["precip_inches"]) for row in history["CLISEW"]["latest_two"]
    ]
    thresholds = [
        Decimal(m["upper_exclusive"]) + Decimal("0.05")
        for m in event["markets"]
        if m["upper_exclusive"] is not None
    ]
    home = ROOT / "recorder"
    ws = prints_and_tops(home, no, (START - 6) * NS, END * NS)
    changes = ws["mirrored_eligible_changes"]
    if ws.get("depth_gaps"):
        raise ValueError("unexpected global gap in interval")
    moves = []
    for r in changes:
        asks = r["eligible_mirrored_no_asks"]
        size = dict(asks).get(str(PRICE), "0") if asks is not None else None
        if not moves or size != moves[-1][1]:
            moves.append([r["as_of_recv_ns"], size])
    runs = [
        [a, b, size]
        for (a, size), (b, _) in zip(moves, moves[1:])
        if size is not None and Decimal(size) > 0
    ]
    if len(runs) != 1 or moves[-1][1] != "0":
        raise ValueError("expected a single closed six-cent interval")
    ((a, b, size),) = runs
    grid = []
    for sec in range(START, END, 60):
        book = five_seconds(changes, sec * NS)
        if not book:
            raise ValueError("minute without confirmed depth")
        best = min(book)
        grid.append([sec, str(best), str(book[best]), str(book.get(PRICE, 0))])
    direct = [
        r for r in ws["direct_no_events"] if a <= r["recv_ns"] < b and r["type"] == "m"
    ]
    wire = []
    for seg in ws["segments"]:
        for typ, now, _, payload in entries(home / "segments" / seg["file"]):
            if typ == "header":
                u = universe(home, payload)
                ids = {
                    u.tokens[t]["i"]: side
                    for t, side in pair.items()
                    if u.tokens[t]["condition_id"] == cid
                }
                if len(ids) != 2:
                    raise ValueError("incomplete pair")
            if typ == "frame" and START * NS <= now < END * NS:
                for tag, i, venue, *args in payload:
                    if tag == "t" and i in ids:
                        wire.append([now, venue, ids[i], *args[:3]])
    bbo_changes = []
    for r in ws["direct_no_events"]:
        if r["type"] == "b":
            cheap = Decimal(r["values"][1]) == PRICE
            if not bbo_changes or cheap != bbo_changes[-1][0]:
                bbo_changes.append([cheap, r["recv_ns"], r["values"]])
    minutes, public = public_evidence(cid, pair, no)
    inside_wire = [r for r in wire if a <= r[0] < b]
    # Whole public seconds overlapping an endpoint cannot establish order there.
    inside_public = [
        r for r in public if a <= r["second"] * NS and (r["second"] + 1) * NS <= b
    ]
    if Counter(
        (r[2], r[3], Decimal(r[4]), Decimal(r[5])) for r in inside_wire
    ) != Counter(
        (r["outcome"], r["side"], Decimal(str(r["price"])), Decimal(str(r["shares"])))
        for r in inside_public
    ):
        raise ValueError(
            "observed counts, sides, prices or sizes differ inside the episode"
        )
    protocol = (
        round(
            datetime.fromisoformat(src["target"]["decision_protocol_utc"]).timestamp()
        )
        * NS
    )
    issue = round(datetime.fromisoformat(src["target"]["issued_utc"]).timestamp()) * NS
    if (
        airport["target"]["decision_protocol_utc"]
        != src["target"]["decision_protocol_utc"]
    ):
        raise ValueError("airport and WFO nominal decision times differ")
    minute_ns = 60 * NS
    airport_tick = -(-max(airport_read, protocol) // minute_ns) * minute_ns
    later = prints_and_tops(home, no, airport_read - 6 * NS, airport_tick + NS)
    airport_5s = five_seconds(later["mirrored_eligible_changes"], airport_tick)
    if later.get("depth_gaps") or not airport_5s:
        raise ValueError("incomplete coverage at first causal airport decision")
    airport_best = min(airport_5s)
    airport_old, airport_new = [
        Decimal(r["precip_inches"]) for r in airport["history"]["CLISEA"]["latest_two"]
    ]
    anchors = {}
    for name, mark in (
        ("issued", issue),
        ("received", received),
        ("issue_plus_ten_minutes", protocol),
        ("airport_received", airport_read),
        ("airport_first_causal_tick", airport_tick),
    ):
        q = evidence_at(home, no, mark)
        anchors[name] = dict(
            recv_ns=mark,
            mirror_ask=q["mirrored_best_no_ask"],
            latest_direct_no=q["latest_direct_no_top"],
            latest_direct_bbo=q["latest_direct_no_bbo_without_size"],
        )
    return dict(
        condition_id=cid,
        token_pair=pair,
        period=[START, END],
        product=src["target"],
        poll_receipts=src["polls"],
        station_readings={pil: v["latest_two"] for pil, v in history.items()},
        airport_update=dict(
            product=airport["target"],
            polls=airport["polls"],
            airport_readings=airport["history"]["CLISEA"]["latest_two"],
            receipt_difference_ns=airport_read - received,
            first_causal_tick_ns=airport_tick,
            tick_minimum_5s_ask=[str(airport_best), str(airport_5s[airport_best])],
            tick_six_cent_shares=str(airport_5s.get(PRICE, 0)),
            newly_crossed_thresholds=[
                str(t) for t in thresholds if airport_old < t <= airport_new
            ],
            ws_segments=later["segments"],
        ),
        all_finite_thresholds=sorted(str(t) for t in thresholds),
        newly_crossed_wfo_thresholds=[
            str(t) for t in thresholds if previous < t <= new
        ],
        source_registry_sha256=sha256(REGISTRY.read_bytes()).hexdigest(),
        ws_segments=ws["segments"],
        ws_depth_gaps=ws.get("depth_gaps", []),
        anchor_books=anchors,
        mirror_changes_ns_size=moves,
        offer_start_ns=a,
        offer_end_exclusive_ns=b,
        observed_ns=b - a,
        offered_shares=size,
        offer_notional_before_fees=str(PRICE * Decimal(size)),
        direct_no_sized_snapshots_during_offer=direct,
        direct_no_bbo_changes_at_six_cents=bbo_changes,
        minute_grid_second_best_shares_and_six_cent_shares=grid,
        public_minutes=minutes,
        public_pair_trades=public,
        ws_pair_trades=wire,
        ws_pair_trades_during_offer=inside_wire,
        public_pair_trades_fully_inside_offer=inside_public,
        public_pair_trades_in_boundary_seconds=[
            r for r in public if r["second"] in (a // NS, b // NS)
        ],
        prior_budget=weather["initial_paper_budget"],
        prior_sha256=sha256(PRIOR.read_bytes()).hexdigest(),
        gamma=settlement(cid, airport_tick // NS),
    )


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
