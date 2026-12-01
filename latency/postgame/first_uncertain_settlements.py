"""Verify the first three settlements after the postgame recorder lost order visibility."""

from collections import defaultdict
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from .engine import BUDGET, CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc


D = Decimal
STOP = 1796110380000000000  # 07:33 UTC exclusive.
GAMMA = "01796110320033847000.jsonl.zst"
# Rows in the sealed WebSocket and Gamma observations, indexed from zero.
SOURCES = [
    (("01796109240028668000.jsonl.zst", 10607), ("01796109450031573000.jsonl.zst", 3548)),
    (("01796110050003197000.jsonl.zst", 2102), (GAMMA, 7877)),
    (("01796109900001785000.jsonl.zst", 8016), (GAMMA, 7879)),
]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def market_receipt(db, wire, market, refs):
    cid, winner = market["condition_id"], market["winner_token"]
    check(market["kind"] == "market" and market["closed"] and winner in market["tokens"]
          and wire["kind"] == "market_resolved" and wire["condition_id"] == cid
          and wire["winning_asset_id"] == winner, "official sources disagree")
    rows = audit_rows(db, cid, STOP)
    signal, = [r for r in rows if r["kind"] == "signal"]
    gap, = [r for r in rows if r["kind"] == "gap"]
    check(signal["body"]["side"] == winner, "signal selected another side")
    checks = defaultdict(list)
    placed_times = set()
    live = json.loads(db.execute("SELECT body FROM markets WHERE cid=?", (cid,)).fetchone()[0])
    for cell, (_, price, _) in CELLS.items():
        events = [r for r in rows if r["cell"] == cell]
        check([r["kind"] for r in events] == ["placed", "censored", "settled"],
              "unexpected fill, release or correction through cutoff")
        placement, censored, settled = events
        order, uncertain, paid = (r["body"] for r in events)
        shares = D(order["shares"])
        placed_times.add(placement["at"])
        check(order["side"] == winner and D(order["price"]) == price
              and placement["at"] < gap["at"] == censored["at"] < market["closed_ms"] * 10**6
              and paid["closed_ms"] == market["closed_ms"] and paid["winner"] == winner
              and settled["at"] == market["recv_ns"] and settled["segment"] == refs[1][0]
              and D(uncertain["known_filled"]) == D(paid["known_shares"]) == D(paid["known_pnl"]) == 0
              and paid["uncertain"] is True, "placement, gap or settlement audit disagrees")
        # The ledger projection can change if a source corrects its winner later.
        # Verify persisted fields while this original settlement is still current.
        state = live["orders"][cell]
        if state["settled_ns"] == settled["at"] and live["winner"] == winner:
            check(state["unknown"] and D(state["possible_fill_upper"]) == shares
                  and D(state["held_at_payment"]) == D(state["cash_release_floor"]) == BUDGET
                  and D(state["cash_paid"]) == BUDGET and D(state["filled"]) == D(state["net"]) == 0,
                  "live projection of this settlement disagrees with bounded audit")
        checks[str(price)].append(shares)
    placed, = placed_times
    prices = {}
    for price, sizes in sorted(checks.items()):
        shares, = set(sizes)
        prices[price] = dict(scenarios_checked=len(sizes), possible_fill_shares=["0", str(shares)],
                             possible_winner_redemption_usd=["0", str(shares)],
                             possible_model_pnl_usd=["0", str((1 - D(price)) * shares)])
    return dict(cid=cid, slug=market["slug"], sides=market["outcomes"],
                selected_and_official_winner=market["outcomes"][market["tokens"].index(winner)],
                winning_token=winner, signal_utc=utc(signal["at"]), placed_utc=utc(placed),
                gap_utc=utc(gap["at"]), official_closed_utc=utc(market["closed_ms"] * 10**6),
                ws_winner_received_utc=utc(wire["recv_ns"]),
                gamma_received_utc=utc(market["source_received_ms"] * 10**6),
                gamma_recorder_event_and_paper_settlement_utc=utc(market["recv_ns"]),
                wire_and_gamma_segment_rows=refs, confirmed_fill_shares="0",
                confirmed_winner_redemption_usd="0", confirmed_pnl_usd="0",
                unknown_fill=True, reserved_usd_per_scenario=str(BUDGET),
                reserve_release_floor_usd_per_scenario=str(BUDGET), limits_usd=prices)


def receipt():
    raw, digests = read_evidence(ROOT, [pointer for refs in SOURCES for pointer in refs])
    uri = (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        check(db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP, "incomplete cutoff")
        markets = [market_receipt(db, raw[w], raw[g], [w, g]) for w, g in SOURCES]
        all_paid = [(cid, cell, json.loads(body)) for cid, cell, body in db.execute(
            "SELECT cid,cell,body FROM audit WHERE kind='settled' AND at_ns<?", (STOP,)
        )]
        uncertain = [(cid, cell) for cid, cell, data in all_paid if data["uncertain"]]
        expected = {(m["cid"], cell) for m in markets for cell in CELLS}
        check(len(uncertain) == len(expected) and set(uncertain) == expected,
              "these are not the first three uncertain settlements")
        paid_fills = sum(D(data["known_shares"]) > 0 for _, _, data in all_paid)
    def totals(group):
        return dict(markets=len(group), reserve_release_usd_per_scenario=str(BUDGET * len(group)),
                    possible_model_pnl_usd_per_scenario={
                        p: ["0", str(sum(D(m["limits_usd"][p]["possible_model_pnl_usd"][1]) for m in group))]
                        for p in group[0]["limits_usd"]})

    return dict(cutoff_exclusive_utc=utc(STOP), sealed_segments_sha256=digests,
                confirmed_filled_orders_settled_across_scenarios=paid_fills,
                markets=markets, new_pair_at_0732=totals(markets[1:]), cumulative=totals(markets))


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False, allow_nan=False))
