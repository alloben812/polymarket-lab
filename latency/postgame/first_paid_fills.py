"""Audit the first paper redemptions of previously filled bids, through 10:01 UTC."""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .engine import BUDGET, CELLS
from .first_capital_limit import cash_text, require
from .first_fill import METADATA, ROOT, read_evidence, utc


D = Decimal
STOP = 1796119260000000000
SHIROKII, QABAZARD = METADATA
IANIN = "0xe84e3058dfecef01896bf6c6f4e34a90a2848cfcde81f8aef559a96ecec4871b"
FAUCON = "0xb2ffc59d6b69acdbd587a4cbc91e8ee93cdfac41018271c2b0f488246b18c0b8"
OPEN = {**METADATA, IANIN: ("01796110740036823000.jsonl.zst", 13957),
        FAUCON: ("01796117400077551000.jsonl.zst", 30662)}
WIRE = "01796119080011221000.jsonl.zst"
GAMMA = "01796119170011021000.jsonl.zst"
CLOSE = {SHIROKII: [(WIRE, 6367), (GAMMA, 35768), (GAMMA, 35769)],
         QABAZARD: [(WIRE, 6364), (GAMMA, 35770), (GAMMA, 35771)]}


@dataclass
class Order:
    shares: Decimal
    held: Decimal = BUDGET
    filled: Decimal = D(0)
    censored: bool = False
    ended: bool = False
    settled: bool = False


def catalog_cycles():
    with (ROOT / "catalog.out").open("rb") as log:
        cycles = [(json.loads(line), sha256(line).hexdigest()) for line in log if line.startswith(b'{"state": "complete"')]
    cycles = [(r, digest) for r, digest in cycles if r["updated_ms"] * 10**6 < STOP][-2:]
    require(len(cycles) == 2 and all(not r["missing_followup"] for r, _ in cycles), "incomplete catalog cycles")
    return [dict(start_utc=utc(r["started_ms"] * 10**6), end_utc=utc(r["updated_ms"] * 10**6),
                 pages=r["pages"], missing_followup=r["missing_followup"], log_line_sha256=digest)
            for r, digest in cycles]


def source_records(rows):
    prints = defaultdict(list)
    sides = {}
    for _, at, cid, cell, kind, segment, raw in rows:
        b = json.loads(raw)
        if kind == "signal":
            sides[cid] = b["side"]
        if kind == "eligible_print" and D(b["fill"]) > 0:
            prints[segment, b["row"]].append((cid, at, cell, b))
    refs = [*OPEN.values(), *prints, *(k for group in CLOSE.values() for k in group)]
    events, hashes = read_evidence(ROOT, refs)
    markets = {}
    for cid, ref in OPEN.items():
        m = events[ref]
        side = sides[cid]
        require(m["kind"] == "market" and not m["closed"] and m["winner_token"] is None
                and m["condition_id"] == cid and side in m["tokens"], "open metadata mismatch")
        markets[cid] = dict(slug=m["slug"], selected=m["outcomes"][m["tokens"].index(side)],
                            selected_token=side, sides=m["outcomes"], saved_open_row=ref,
                            saved_open_http_utc=utc(m["source_received_ms"] * 10**6),
                            saved_open_recorder_utc=utc(m["recv_ns"]), official_winner_at_cutoff=None)
        if cid in CLOSE:
            wire, closed, paid = (events[k] for k in CLOSE[cid])
            require([r["kind"] for r in (wire, closed, paid)] == ["market_resolved", "market", "settlement"]
                    and all(r["condition_id"] == cid and r["winner_token"] == side for r in (wire, closed, paid))
                    and closed["closed"] and closed["closed_ms"] == paid["closed_ms"]
                    and closed["source_received_ms"] == paid["source_received_ms"]
                    and closed["recv_ns"] == paid["recv_ns"], "source outcomes disagree")
            markets[cid].update(official_winner_at_cutoff=markets[cid]["selected"], close_source_rows=CLOSE[cid],
                                official_close_utc=utc(closed["closed_ms"] * 10**6),
                                ws_venue_utc=utc(wire["venue_ms"] * 10**6), ws_received_utc=utc(wire["recv_ns"]),
                                gamma_http_utc=utc(closed["source_received_ms"] * 10**6),
                                recorder_and_settlement_utc=utc(closed["recv_ns"]))
    public = []
    for ref, hits in prints.items():
        r = events[ref]
        cid = r["condition_id"]
        side = sides[cid]
        p = D(r["price"])
        level = p if r["asset_id"] == side else 1 - p
        require(r["kind"] == "last_trade_price" and r["asset_id"] in events[OPEN[cid]]["tokens"]
                and r["side"] == ("SELL" if r["asset_id"] == side else "BUY"), "print direction")
        for c, at, cell, b in hits:
            require(c == cid and at == r["recv_ns"] and b["token"] == r["asset_id"] and b["side"] == r["side"]
                    and D(b["volume"]) == D(r["size"]) and b["venue_ms"] == r["venue_ms"]
                    and D(b["level"]) == level * 10_000 and D(b["fill"]) <= D(r["size"])
                    and level <= CELLS[cell][1], "paper fill disagrees with sealed print")
        public.append(dict(cid=cid, source_row=ref, received_utc=utc(r["recv_ns"]), venue_utc=utc(r["venue_ms"] * 10**6),
                           public_side=r["side"], public_token_name=events[OPEN[cid]]["outcomes"][
                               events[OPEN[cid]]["tokens"].index(r["asset_id"])], public_price=r["price"],
                           public_size=r["size"], public_fee_rate_bps=r.get("fee_rate_bps"),
                           selected_side_price=str(level), fills_by_account={cell: b["fill"] for _, _, cell, b in hits}))
    return markets, public, hashes


def receipt():
    with closing(sqlite3.connect((ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP, "unsealed cutoff")
        rows = db.execute("SELECT seq,at_ns,cid,cell,kind,segment,body FROM audit WHERE at_ns<? ORDER BY seq", (STOP,)).fetchall()
    markets, prints, hashes = source_records(rows)
    cash = {cell: D(budget) for cell, (budget, _, _) in CELLS.items()}
    orders = defaultdict(dict)
    paid = defaultdict(dict)
    placements = {}
    skips = defaultdict(Counter)
    sides, winners, gaps = {}, {}, set()
    digest = sha256()
    for seq, at, cid, cell, kind, seg, raw in rows:
        digest.update(json.dumps([seq, at, cid, cell, kind, seg, raw], separators=(",", ":")).encode() + b"\n")
        b = json.loads(raw)
        if kind == "signal":
            sides[cid] = b["side"]
            continue
        if kind == "market_closed":
            if b["winner"]:
                winners[cid] = b["winner"]
            continue
        if kind in ("gap", "tick_conflict"):
            continue
        _, limit, _ = CELLS[cell]
        if kind in ("placed", "not_placed") and cid == FAUCON:
            placements[cell] = dict(at_utc=utc(at), free_before=cash_text(cash[cell]), action=kind,
                                    reason=b.get("reason"))
        if kind == "not_placed":
            skips[cell][b["reason"]] += 1
            if b["reason"] == "capital":
                require(cash[cell] < BUDGET, "sufficient cash at a capital refusal")
            continue
        if kind == "placed":
            require(cash[cell] >= BUDGET and cid not in orders[cell]
                    and D(b["price"]) == limit and b["side"] == sides[cid], "invalid placement")
            orders[cell][cid] = Order(D(b["shares"]))
            cash[cell] -= BUDGET
            continue
        o = orders[cell][cid]
        if kind == "eligible_print":
            o.filled += D(b["fill"])
            require(o.filled <= o.shares, "overfill")
        elif kind == "censored":
            require(o.filled == D(b["known_filled"]), "gap quantity disagreement")
            o.censored = True
            if cid in CLOSE:
                gaps.add((cid, utc(at), b["reason"]))
        elif kind == "order_end":
            require(not o.ended and D(b["filled"]) == o.filled and not o.censored, "incorrect order end")
            o.ended = True
            release = D(b["released"])
            require(0 <= release <= o.held, "invalid release")
            cash[cell] += release
            o.held -= release
        elif kind == "settled":
            require(not o.settled and winners[cid] == b["winner"] == sides[cid],
                    "unexpected correction or losing side in fixed window")
            cost = limit * o.filled
            pnl = o.filled - cost
            require(o.filled == D(b["known_shares"]) and pnl == D(b["known_pnl"])
                    and o.censored == b["uncertain"], "settlement quantity, P&L or censoring differs")
            if cid in CLOSE:
                require(utc(at) == markets[cid]["recorder_and_settlement_utc"]
                        and utc(b["closed_ms"] * 10**6) == markets[cid]["official_close_utc"], "wrong settlement times")
                upper = o.shares if o.censored else o.filled
                paid[cell][cid] = dict(known_shares=str(o.filled), cost=cash_text(cost), redemption=cash_text(o.filled),
                                       known_pnl=cash_text(pnl), unknown_shares_upper=str(upper-o.filled),
                                       pnl_upper=cash_text((1-limit)*upper), held_before=cash_text(o.held),
                                       cash_released=cash_text(o.held+pnl), model_fee_usd="0")
            else:
                require(not o.filled, "another known paid fill before cutoff")
            cash[cell] += o.held + pnl
            o.held = D(0)
            o.settled = True
        else:
            raise ValueError(f"unhandled audit event {kind}")
    accounts = {}
    for cell, (budget, limit, _) in CELLS.items():
        require(set(paid[cell]) == set(CLOSE), "missing settlement")
        holdings = orders[cell]
        pending = {cid: dict(shares=str(o.filled), cost=cash_text(o.filled * limit))
                   for cid, o in holdings.items() if o.filled and not o.settled}
        require(set(pending) <= {IANIN, FAUCON} and not set(pending) & winners.keys(), "unexpected open filled position")
        held = sum(o.held for o in holdings.values())
        net = sum(D(v["known_pnl"]) for v in paid[cell].values())
        upper = sum(D(v["pnl_upper"]) for v in paid[cell].values())
        require(cash[cell] + held == budget + net, "cash and all outstanding reserves do not reconcile")
        accounts[cell] = dict(settled_pair=paid[cell], pair_pnl_known=cash_text(net), pair_pnl_upper=cash_text(upper),
                              orders_placed=len(holdings), capital_refusals=skips[cell]["capital"],
                              confirmed_loss_count=0, open_filled_positions=pending,
                              still_live_orders=sum(not (o.ended or o.censored or o.settled) for o in holdings.values()),
                              censored_unsettled_orders=sum(o.censored and not o.settled for o in holdings.values()),
                              cash_free=cash_text(cash[cell]), cash_reserved=cash_text(held),
                              faucon_attempt=placements[cell])
    return dict(cutoff_exclusive_utc=utc(STOP), audit_rows=len(rows), ordered_audit_sha256=digest.hexdigest(),
                catalog_cycles=catalog_cycles(), source_sha256=hashes, markets=markets,
                censoring=[dict(cid=cid, at_utc=t, reason=r) for cid, t, r in sorted(gaps)],
                public_prints_for_all_known_fills=prints, accounts=accounts)


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False, allow_nan=False))
