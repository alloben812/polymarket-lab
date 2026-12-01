"""Trace the first observed fill difference between the two postgame queue models."""

from collections import defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .capture import read_segment
from .engine import CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc

D = Decimal
END = 1796112060000000000  # 08:01:00 UTC, exclusive
META = ("01796110740036823000.jsonl.zst", 13957)
SEED = ("01796111190006693000.jsonl.zst", 4425)
NS = 10**9
LOW, HIGH = D(".990"), D(".995")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def first_difference(db):
    amounts = defaultdict(dict)
    sql = "SELECT at_ns,cid,cell,body FROM audit WHERE kind='eligible_print' AND at_ns<? ORDER BY at_ns,seq"
    for at, cid, cell, raw in db.execute(sql, (END,)):
        capital, price, model = CELLS[cell]
        amount = D(json.loads(raw)["fill"])
        key = at, cid, capital, price
        amounts[key][model] = amounts[key].get(model, D(0)) + amount
    return next((at, cid) for (at, cid, _, _), sizes in amounts.items()
                if sizes.get("conservative", 0) != sizes.get("estimated_cancels", 0))


def tape(cid, side, placed, first, files):
    depth, initial = {}, {}
    changes, prints = [], []
    manifest = sha256()
    for path in files:
        manifest.update(path.name.encode() + b" " + sha256(path.read_bytes()).hexdigest().encode() + b"\n")
        for i, w in enumerate(read_segment(path)):
            t, kind = w["recv_ns"], w["kind"]
            if t >= END or (path.name, i) < SEED:
                continue
            check(kind != "gap" or w.get("condition_id") not in (None, cid), "feed gap in replay")
            if w.get("condition_id") != cid:
                continue
            if t >= placed and not initial:
                initial = depth.copy()
            if kind == "last_trade_price" and t > placed:
                prints.append((path.name, i, w))
            if kind not in ("price_change", "book") or w.get("asset_id") != side or t > first:
                continue
            levels = {}
            if kind == "book":
                bids = {D(p): D(q) for p, q in w["bids"]}
                levels = {p: bids.get(p, D(0)) for p in (LOW, HIGH)}
            elif w["side"] == "BUY" and D(w["price"]) in (LOW, HIGH):
                levels[D(w["price"])] = D(w["size"])
            for price, value in levels.items():
                old = depth.get(price)
                if placed < t and price == LOW and value != old:
                    changes.append((t, old, value, path.name, i))
                depth[price] = value
    return initial, changes, prints, manifest.hexdigest()


def receipt():
    sources, source_hash = read_evidence(ROOT, [META, SEED])
    market = sources[META]
    with closing(sqlite3.connect((ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        check(db.execute("SELECT max(through) FROM segments").fetchone()[0] >= END, "unsealed cutoff")
        first, cid = first_difference(db)
        rows = audit_rows(db, cid, END)
        signal, = [r for r in rows if r["kind"] == "signal"]
        side = signal["body"]["side"]
        placements = {r["cell"]: r for r in rows if r["kind"] == "placed"}
        check(set(placements) == set(CELLS), "did not place all alternatives")
        placed, = {r["at"] for r in placements.values()}
        check(cid == market["condition_id"] and market["recv_ns"] < signal["at"] < placed
              and not market["closed"] and not market["winner_token"] and side in market["tokens"]
              and sources[SEED]["asset_id"] == side and sources[SEED]["kind"] == "book", "wrong metadata or seed")
        check(all(r["kind"] in {"signal", "placed", "eligible_print", "order_end", "tick_conflict"}
                  for r in rows), "unexpected accounting event")
        names = [n for (n,) in db.execute("SELECT id FROM segments WHERE id>=? ORDER BY id", (SEED[0],))
                 if int(n.split(".")[0]) < END]
    files = [ROOT / "segments" / n for n in names]
    initial, changes, prints, digest = tape(cid, side, placed, first, files)
    first_wire, = [w for _, _, w in prints if w["recv_ns"] == first]
    check(initial == {LOW: D(600), HIGH: D(0)}, "raw initial depth differs")
    check(all(w["recv_ns"] >= first for _, _, w in prints), "earlier market trade before the queue difference")
    drops = [d for d in changes if d[1] > d[2]]
    matured = [d for d in drops if d[0] + NS <= first]
    unmatched, = [d for d in drops if d[0] + NS > first]
    reduction = sum(old - new for _, old, new, _, _ in matured)
    check(reduction == D("581.41") and unmatched[1] - unmatched[2] == D(first_wire["size"]),
          "raw queue changes differ from the six matured drops or matched last reduction")
    side_index = market["tokens"].index(side)
    public = []
    wire_map = {}
    for seg, i, w in prints:
        choice = market["tokens"].index(w["asset_id"])
        opposite = choice != side_index
        qualifies = w["side"] == ("BUY" if opposite else "SELL")
        level = 1 - D(w["price"]) if opposite else D(w["price"])
        public.append(dict(venue_utc=utc(w["venue_ms"] * 10**6), received_utc=utc(w["recv_ns"]),
                           market_side=market["outcomes"][choice], taker=w["side"], wire_price=w["price"],
                           size=w["size"], equivalent_sell_price_on_selected_side=str(level) if qualifies else None,
                           segment=seg, row=i, transaction_hash_sha256=w["transaction_hash"]))
        wire_map[seg, i] = w, qualifies, level
    scenarios = {}
    for cell, (_, price, model) in CELLS.items():
        placement = placements[cell]["body"]
        check(placement["side"] == side and D(placement["price"]) == price
              and D(placement["ahead"]) == initial[price], "initial queue differs from wire depth")
        ahead = initial[price] - (reduction if model == "estimated_cancels" and price == LOW else 0)
        size = D(placement["shares"])
        filled = D(0)
        evidence = []
        for r in (x for x in rows if x["kind"] == "eligible_print" and x["cell"] == cell):
            b = r["body"]
            w, qualifies, level = wire_map[r["segment"], b["row"]]
            check(qualifies and w["recv_ns"] == r["at"] and w["venue_ms"] == b["venue_ms"]
                  and w["asset_id"] == b["token"] and w["side"] == b["side"]
                  and level * 10000 == b["level"] and level <= price
                  and D(w["size"]) == D(b["volume"]) and D(b["ahead_before"]) == ahead, "print or queue mismatch")
            volume = D(w["size"])
            fill = min(size - filled, max(D(0), volume - ahead))
            ahead = max(D(0), ahead - volume)
            check(fill == D(b["fill"]), "fill differs from independent queue arithmetic")
            evidence.append(dict(utc=utc(r["at"]), ahead_before=b["ahead_before"],
                                 fill=str(fill), ahead_after=str(ahead)))
            filled += fill
        end, = [r for r in rows if r["kind"] == "order_end" and r["cell"] == cell]
        paid = price * filled
        check(end["body"]["reason"] == "bid_exit" and D(end["body"]["filled"]) == filled
              and D(end["body"]["released"]) + paid == D(50), "end-of-order collateral differs")
        short = f"{price}|{model}"
        report = dict(limit=str(price), initial_ahead=str(initial[price]), placed_shares=str(size),
                      prints=evidence, filled=str(filled), cost_usd=str(paid),
                      return_if_winner_usd=str(filled), pnl_if_win_usd=str(filled-paid),
                      pnl_if_loss_usd=str(-paid if paid else D(0)), exit_utc=utc(end["at"]),
                      unused_reserve_released_usd=end["body"]["released"])
        check(short not in scenarios or scenarios[short] == report, "separate budgets produced different fills")
        scenarios[short] = report
    return dict(cutoff_exclusive_utc=utc(END), market_id=cid, match=market["outcomes"],
                selected=market["outcomes"][side_index], signal_utc=utc(signal["at"]), placement_utc=utc(placed),
                first_fill_difference_utc=utc(first), official_outcome_at_cutoff=None,
                source_refs=dict(market=META, initial_book=SEED), source_sha256=source_hash,
                read_segments=dict(first=names[0], last=names[-1], count=len(names), manifest_sha256=digest),
                independent_budgets_usd=[1000, 5000], visible_low_bid_changes=[
                    dict(utc=utc(t), before=str(a), after=str(b), segment=s, row=i)
                    for t, a, b, s, i in changes],
                cumulative_unmatched_decrease=str(reduction), matched_decrease=str(unmatched[1]-unmatched[2]),
                matched_decrease_to_trade_microseconds=(first-unmatched[0]) // 1000,
                all_market_prints_after_placement=public, scenario_results=scenarios)


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False, allow_nan=False))
