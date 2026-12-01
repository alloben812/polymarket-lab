"""Reconstruct the first three capital-limited paper signals from the receipt-time ledger."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal, ROUND_FLOOR
from hashlib import sha256
import json
import sqlite3

from .engine import BUDGET, CELLS
from .first_fill import ROOT, read_evidence, utc


D = Decimal
STOP = int(datetime(2026, 12, 1, 9, 25, tzinfo=UTC).timestamp()) * 10**9
META = [
    ("01796115660011491000.jsonl.zst", 11241),
    ("01796114340162605000.jsonl.zst", 8402),
    ("01796115660011491000.jsonl.zst", 11242),
]


def require(test, why):
    if not test:
        raise ValueError(why)


def cash_text(value):
    # Every order price has three decimals; quantity is floored to two decimals.
    require(value == value.quantize(D("0.00001")), "amount exceeds the recorded precision")
    return format(value, ".5f")


def receipt():
    with closing(sqlite3.connect((ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP, "unsealed cutoff")
        rows = db.execute("SELECT seq,at_ns,cid,cell,kind,segment,body FROM audit WHERE at_ns<? ORDER BY seq", (STOP,)).fetchall()
    affected = list(dict.fromkeys(cid for _, _, cid, _, kind, _, raw in rows
                                  if kind == "not_placed" and json.loads(raw)["reason"] == "capital"))
    observations, hashes = read_evidence(ROOT, META)
    metas = {observations[ref]["condition_id"]: (ref, observations[ref]) for ref in META}
    require(affected == list(metas), "the first capital skips differ by time or market")

    cash = {c: D(initial) for c, (initial, _, _) in CELLS.items()}
    holds = {c: defaultdict(Decimal) for c in CELLS}
    states = {}
    sides = {}
    outcomes = {}
    counts = {c: Counter(placed=0, capital_skips=0) for c in CELLS}
    attempts = {cid: {} for cid in affected}
    digest = sha256()
    for sequence, at, cid, cell, kind, segment, raw in rows:
        canonical = json.dumps([sequence, at, cid, cell, kind, segment, raw], separators=(",", ":")).encode()
        digest.update(canonical + b"\n")
        b = json.loads(raw)
        if kind == "signal":
            sides[cid] = at, b["side"]
            continue
        if kind == "market_closed":
            if b["winner"]:
                outcomes[cid] = b["winner"]
            require(cid not in affected, "target market closed by cutoff")
            continue
        if kind in ("gap", "tick_conflict"):
            continue
        require(cell in CELLS, "unexpected scenario")
        initial, price, _ = CELLS[cell]
        before = cash[cell]
        qty = (BUDGET / price).quantize(D("0.01"), rounding=ROUND_FLOOR)
        if kind == "placed":
            require((cell, cid) not in states, "repeated placement")
            require(before >= BUDGET and b["side"] == sides[cid][1] and D(b["price"]) == price
                    and D(b["shares"]) == qty, "incorrect purchase reservation")
            cash[cell] -= BUDGET
            holds[cell][cid] = BUDGET
            states[cell, cid] = "open"
            counts[cell]["placed"] += 1
        elif kind == "not_placed":
            require(b["reason"] == "capital" and before < BUDGET and (cell, cid) not in states, "unexpected skip")
            counts[cell]["capital_skips"] += 1
        elif kind == "censored":
            states[cell, cid] = "censored"
        elif kind == "order_end":
            released = D(b["released"])
            require(0 <= released <= holds[cell][cid], "release exceeds reserved amount")
            holds[cell][cid] -= released
            cash[cell] += released
            states[cell, cid] = "ended"
        elif kind == "settled":
            # Every prior settlement in this fixed interval has zero known fill.
            # In an uncertain case the side won, so its full remaining reserve can be released.
            require(D(b["known_shares"]) == D(b["known_pnl"]) == 0 and outcomes[cid] == b["winner"]
                    and (not b["uncertain"] or sides[cid][1] == b["winner"]), "different settlement rule required")
            cash[cell] += holds[cell].pop(cid, D(0))
            states[cell, cid] = "settled"
        elif kind == "eligible_print":
            require(cid not in affected or D(b["fill"]) == 0, "target market has a fill")
        else:
            raise ValueError(f"unhandled ledger event {kind}")
        require(cash[cell] >= 0 and min(holds[cell].values(), default=0) >= 0
                and cash[cell] + sum(holds[cell].values()) == initial, "capital invariant failed")
        if cid in attempts and kind in ("placed", "not_placed"):
            require(at == sides[cid][0] + 10**9 and cell not in attempts[cid], "duplicate or mistimed attempt")
            attempts[cid][cell] = dict(free_before_usd=cash_text(before), action=kind,
                                       free_after_usd=cash_text(cash[cell]))
    markets = []
    for cid in affected:
        ref, m = metas[cid]
        at, side = sides[cid]
        require(m["kind"] == "market" and not m["closed"] and not m["winner_token"]
                and m["recv_ns"] < at and set(attempts[cid]) == set(CELLS), "market or scenario missing")
        markets.append(dict(cid=cid, slug=m["slug"], players=m["outcomes"],
                            selected=m["outcomes"][m["tokens"].index(side)], source_row=ref,
                            signal_utc=utc(at), attempt_utc=utc(at + 10**9), confirmed_paper_fill_shares="0",
                            official_winner_at_cutoff=None, accounts=attempts[cid]))
    accounts = {}
    for c, (initial, _, _) in CELLS.items():
        by_state = Counter()
        for cid, held in holds[c].items():
            if held:
                by_state[states[c, cid]] += held
        accounts[c] = dict(**counts[c], free_usd=cash_text(cash[c]), reserved_usd=cash_text(D(initial)-cash[c]),
                           reserved_by_order_state_usd={k: cash_text(v) for k, v in sorted(by_state.items())})
    return dict(cutoff_exclusive_utc=utc(STOP), per_order_reservation_usd=str(BUDGET),
                quantity_rule="floor(50/limit, 0.01 share); compare unrounded free cash against USD 50",
                audit_rows=len(rows), sha256_ordered_audit_rows=digest.hexdigest(), source_segment_sha256=hashes,
                distinct_capital_limited_signals=len(affected), markets=markets, accounts_at_cutoff=accounts)


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
