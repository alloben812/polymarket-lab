"""First .995 fill on only one paper queue, frozen at 13:07 UTC on December 1."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capture import read_segment
from .engine import CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .first_queue_divergence import check

END = 1796130420000000000
RATE = D("0.995")
META = ("01796094840399520000.jsonl.zst", 263)
SEED = ("01796129040013949000.jsonl.zst", 578)


def first_asymmetric_fill(db):
    first = defaultdict(dict)
    for at, cid, cell, seg, raw in db.execute(
        "select at_ns,cid,cell,segment,body from audit where at_ns<? and kind='eligible_print' and cell like '%|0.995|%' order by at_ns,seq",
        (END,),
    ):
        b = json.loads(raw)
        budget, price, model = CELLS[cell]
        if D(b["fill"]) > 0:
            first[budget, cid].setdefault(model, (at, seg, b["row"]))
    # Compare the first positive fill on each actual wire row, even if the other
    # queue later caught up or the position never reached its full order size.
    separate = [
        (min(events.values()), budget, cid)
        for (budget, cid), events in first.items()
        if len(events) != 2 or len(set(events.values())) != 1
    ]
    first_event, budget, cid = min(separate)
    prior = Counter(
        b for (b, _), events in first.items() if min(events.values()) < first_event
    )
    return first_event, budget, cid, dict(prior)


def wire(market, side, placed, through, files):
    cid = market["condition_id"]
    price = None
    initial = None
    changes = []
    prints = []
    manifest = sha256()
    for f in files:
        manifest.update(
            f.name.encode() + b" " + sha256(f.read_bytes()).hexdigest().encode() + b"\n"
        )
        for i, w in enumerate(read_segment(f)):
            t = w["recv_ns"]
            kind = w["kind"]
            ref = (f.name, i)
            if ref < SEED or t > through:
                continue
            check(
                not (kind == "gap" and w.get("condition_id") in (None, cid)),
                "unobserved queue interval",
            )
            if w.get("condition_id") != cid:
                continue
            if t > placed and initial is None:
                initial = price
            if kind == "last_trade_price" and t > placed:
                token = w["asset_id"]
                check(token in market["tokens"], "unexpected public token")
                if (w["side"], token == side) in [("SELL", True), ("BUY", False)]:
                    equivalent = D(w["price"]) if token == side else 1 - D(w["price"])
                    prints.append((ref, w, equivalent))
            if w.get("asset_id") != side:
                continue
            if kind == "book":
                new = {D(p): D(q) for p, q in w["bids"]}.get(RATE, D(0))
            elif (
                kind == "price_change" and w["side"] == "BUY" and D(w["price"]) == RATE
            ):
                new = D(w["size"])
            else:
                continue
            if price is not None and price != new and t > placed:
                changes.append((t, price, new, ref))
            price = new
    return initial, changes, prints, manifest.hexdigest()


def receipt():
    meta, hashes = read_evidence(ROOT, [META, SEED])
    market = meta[META]
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        check(
            db.execute("select max(through) from segments").fetchone()[0] >= END,
            "cutoff not reached",
        )
        first, budget, cid, prior = first_asymmetric_fill(db)
        rows = audit_rows(db, cid, END)
        (signal,) = [r for r in rows if r["kind"] == "signal"]
        side = signal["body"]["side"]
        placed = signal["at"] + 10**9
        check(
            cid == market["condition_id"]
            and budget == 5000
            and meta[SEED]["asset_id"] == side
            and meta[SEED]["kind"] == "book",
            "unexpected target",
        )
        last = max(r["at"] for r in rows if r["kind"] == "eligible_print")
        lastseg = max(r["segment"] for r in rows if r["kind"] == "eligible_print")
        files = [
            ROOT / "segments" / n
            for (n,) in db.execute(
                "select id from segments where id between ? and ? order by id",
                (SEED[0], lastseg),
            )
        ]
    initial, changes, sells, manifest = wire(market, side, placed, last, files)
    prints = [(ref, w, p) for ref, w, p in sells if p <= RATE]
    check(
        prints and (prints[0][1]["recv_ns"], *prints[0][0]) == first,
        "earlier eligible wire row",
    )
    first_ns = first[0]
    mature = []
    reduction = D(0)
    for t, old, new, ref in changes:
        if t >= first_ns:
            continue
        check(
            old > new and t + 10**9 < first_ns,
            "queue drop coincided with a qualifying sale",
        )
        reduction += old - new
        mature.append(
            dict(
                at=utc(t),
                mature=utc(t + 10**9),
                before=str(old),
                after=str(new),
                row=ref,
            )
        )
    check(
        reduction == initial
        and len(prints) == len({w["transaction_hash"] for _, w, _ in prints}) == 2,
        "unexpected queue or duplicate trade",
    )
    check(
        not any(
            r["kind"]
            in (
                "settled",
                "market_closed",
                "censored",
                "outcome_conflict",
                "payout_revoked",
            )
            for r in rows
        ),
        "position closed or became uncertain before cutoff",
    )
    accounts = {}
    for cell, (cash, limit, model) in CELLS.items():
        own = [r for r in rows if r["cell"] == cell]
        (attempt,) = [r for r in own if r["kind"] in ("placed", "not_placed")]
        events = [r for r in own if r["kind"] == "eligible_print"]
        order = attempt["body"]
        check(attempt["at"] == placed, "mistimed placement attempt")
        if cash == 1000:
            check(
                attempt["kind"] == "not_placed"
                and order["reason"] == "capital"
                and not events,
                "smaller account received a fill",
            )
            accounts[cell] = dict(action="not_placed_capital", filled="0")
            continue
        check(
            attempt["kind"] == "placed"
            and D(order["price"]) == limit
            and order["side"] == side,
            "incorrect order",
        )
        qualified = [(ref, w, p) for ref, w, p in prints if p <= limit]
        check(len(qualified) == len(events), "eligible prints differ from public tape")
        ahead = D(order["ahead"])
        total = D(0)
        history = []
        if limit == RATE:
            check(ahead == initial, "initial depth differs from placement")
            if model == "estimated_cancels":
                ahead -= reduction
        for (ref, w, p), event in zip(qualified, events, strict=True):
            b = event["body"]
            vol = D(w["size"])
            qty = min(D(order["shares"]) - total, max(D(0), vol - ahead))
            check(
                ref == (event["segment"], b["row"])
                and event["at"] == w["recv_ns"]
                and b["venue_ms"] == w["venue_ms"]
                and b["token"] == w["asset_id"]
                and b["side"] == w["side"]
                and D(b["volume"]) == vol
                and D(b["level"]) == p * 10000
                and D(b["ahead_before"]) == ahead
                and D(b["fill"]) == qty,
                "queue arithmetic diverged",
            )
            history.append(dict(ahead_before=b["ahead_before"], fill=b["fill"]))
            total += qty
            ahead = max(D(0), ahead - vol)
        accounts[cell] = dict(
            action="placed",
            initial_ahead=order["ahead"],
            fills=history,
            filled=str(total),
            ahead_after_last_trade=str(ahead),
            known_cost_usd=str(total * limit),
            pnl_if_win_on_known_qty=str(total * (1 - limit)),
            pnl_if_loss_on_known_qty=str(-total * limit),
        )
    return dict(
        cutoff_exclusive=utc(END),
        cid=cid,
        market=market["slug"],
        players=market["outcomes"],
        side=market["outcomes"][market["tokens"].index(side)],
        prior_markets_with_simultaneous_first_positive_0995_by_budget=prior,
        first_positive_split=utc(first_ns),
        signal=utc(signal["at"]),
        attempt=utc(placed),
        unmatched_matured_drops=mature,
        nearby_sells_above_limit=[
            dict(
                row=ref,
                utc=utc(w["recv_ns"]),
                side=w["side"],
                price=w["price"],
                size=w["size"],
                equivalent_sell_on_selected_side=str(p),
            )
            for ref, w, p in sells
            if p > RATE
            and any(
                abs(w["recv_ns"] - t) <= 10**9 for t, _, _, _ in changes if t < first_ns
            )
        ],
        public_sells=[
            dict(
                utc=utc(w["recv_ns"]),
                asset=w["asset_id"],
                side=w["side"],
                price=w["price"],
                size=w["size"],
                tx=w["transaction_hash"],
                row=ref,
            )
            for ref, w, _ in prints
        ],
        accounts=accounts,
        official_winner=None,
        wire_segment_count=len(files),
        first_segment=files[0].name,
        last_segment=files[-1].name,
        wire_manifest_sha256=manifest,
        source_sha256=hashes,
        market_audit_sha256=sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
