"""Audit Brenda Lee's reward-list exit and both paper queues from sealed local inputs."""

from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
import io
import json

import zstandard

from latency.rewards.age_spread import read_only
from latency.rewards.capture import ROOT
from latency.rewards.formula import SCALE, levels
from latency.rewards.protocol_report import multi_rate
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_sample
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import account_home, verify_decision
from latency.rewards.roster_hour_receipt import utc


START = int(datetime(2026, 12, 2, 15, tzinfo=UTC).timestamp() // 60)
END = START + 60
CID = "0xa429b725792547881acc987bdd7ac1e98575792baec7808e30a585518c28446f"
HOME = ROOT / "quoter"


def prices(book):
    return [max(levels(book, "bids")) / SCALE, min(levels(book, "asks")) / SCALE]


def listing(tick, cid=CID):
    path = ROOT / "minutes" / f"{tick}.jsonl.zst"
    slot = json.loads((ROOT / "slots" / f"{tick}.json").read_bytes())
    current, multi, tokens, books, end = [], [], {}, {}, []
    identifier = cid.encode()
    with zstandard.open(path, "rb") as raw, io.BufferedReader(raw) as lines:
        for line in lines:
            if identifier not in line and not line.startswith(b'{"type":"end",'):
                continue
            row = json.loads(line)
            kind = row["type"]
            if kind == "current":
                current.extend(
                    m["total_daily_rate"]
                    for m in row["configs"]
                    if m["condition_id"] == cid
                )
            elif kind == "multi":
                for market in row["markets"]:
                    if market["condition_id"] == cid:
                        multi.append(multi_rate(market, tick))
                        tokens.update(
                            (t["token_id"], t["outcome"]) for t in market["tokens"]
                        )
            elif kind == "books":
                for book in row["books"]:
                    if book["market"] == cid:
                        books[book["asset_id"]] = [
                            utc(row["received_ms"]),
                            prices(book),
                        ]
            elif kind == "end":
                end.append({k: v for k, v in row.items() if k != "type"})
    assert len(end) == 1 and end[0]["minute"] == tick
    assert all(slot.get(k) == v for k, v in end[0].items())
    assert slot["universe_closed"] and slot["multi_closed"]
    market = dict(
        current_rates=sorted(set(current)),
        multi_rates=sorted(set(multi)),
        books={tokens.get(t, t): b for t, b in books.items()},
    )
    totals = {
        k: slot[k]
        for k in ("current_eligible", "multi_eligible", "eligible", "finished_ms")
    }
    return market, totals


def market_hour():
    listed, probed, trades, boundary = {}, {}, {}, {}
    for tick in range(START, END):
        clock = utc(tick * 60000)
        evidence, totals = listing(tick)
        if tick in (START + 5, START + 6):
            boundary[clock] = totals
        if any(evidence.values()):
            listed[clock] = evidence
        pair = read_sample(HOME, tick).get(CID)
        if pair:
            probed[utc(pair["book_ms"])] = {
                k: prices(pair[k]) for k in ("yes_book", "no_book")
            }
        tape = print_receipt(ROOT, tick)
        assert (
            tape
            and tape["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= tape["bracket_latest_s"]
        )
        count = tape["counts"].get(CID, 0)
        prints = [p for p in tape["rewarded_prints"] if p[1] == CID]
        if count or prints:
            trades[clock] = dict(
                all_market_count=count, detailed_reward_market_prints=prints
            )
    return dict(
        complete_current_and_multi_scans=END - START,
        full_trade_minutes=END - START,
        occurrences_in_wide_scans=listed,
        boundary_scans=boundary,
        accepted_targeted_probes=probed,
        trades=trades,
    )


def paper(strategy):
    home = account_home(HOME, strategy)
    rosters, evaluated, records, coverage = {}, {}, Counter(), Counter()
    balances, inventory_minutes, unmatched, brenda_events = {}, Counter(), [], Counter()
    first_missing = None
    with closing(read_only(home / "paper.sqlite")) as db:
        db.execute("BEGIN")
        sql = """SELECT d.minute,d.observed_ms,d.reason,d.payload,a.records,a.audit
                 FROM decisions d LEFT JOIN accounted a USING(minute)
                 WHERE d.minute BETWEEN ? AND ? ORDER BY d.minute"""
        rows = list(db.execute(sql, (START, END)))
        assert [r[0] for r in rows] == list(range(START, END + 1))
        for tick, observed, reason, raw, logs_blob, audit_blob in rows:
            assert reason == "sealed"
            decision = verify_decision(db, tick, raw, observed, reason, strategy)
            chosen = decision["roster"]
            if tick in (START, END):
                assert decision["ranked_minute"] == tick
                rosters[utc(tick * 60000)] = dict(
                    observed=utc(observed),
                    source=utc(decision["source_minute"] * 60000),
                    roster={r["cid"]: r["slug"] for r in decision["rows"]},
                    selected=len(chosen),
                    priced=sum(r["mid"] is not None for r in decision["rows"]),
                )
                assert set(rosters[utc(tick * 60000)]["roster"]) == set(chosen)
            logs, audit = unpack(logs_blob), unpack(audit_blob)
            assert audit["public_prints_available"]
            if tick == END:
                return dict(
                    rosters=rosters,
                    selected_and_priced_hour=coverage,
                    brenda_decisions=evaluated,
                    first_missing_selected_decision=first_missing,
                    queue_balances_hour=balances,
                    brenda_inventory_minutes=inventory_minutes,
                    all_ledger_events_hour=records,
                    brenda_input_events_hour=brenda_events,
                    brenda_unmatched_minutes=unmatched,
                    next_hour_first_ledger_events=Counter(r["kind"] for r in logs),
                )
            coverage["selected"] += len(chosen)
            coverage["priced"] += sum(r["mid"] is not None for r in decision["rows"])
            coverage["brenda_selected"] += CID in chosen
            for row in decision["rows"]:
                if row["cid"] == CID:
                    evaluated[utc(tick * 60000)] = dict(
                        observed=utc(observed),
                        source=utc(decision["source_minute"] * 60000),
                        book=utc(row["book_ms"]),
                        eligible=row["eligible"],
                        mid=row["mid"],
                        pair_collateral=row["collateral"],
                        rate=row["rate"],
                    )
            if (
                CID in chosen
                and utc(tick * 60000) not in evaluated
                and first_missing is None
            ):
                first_missing = dict(
                    minute=utc(tick * 60000),
                    observed=utc(observed),
                    source=utc(decision["source_minute"] * 60000),
                )
            for model, state in audit["summary"].items():
                held = any(m["cid"] == CID for m in state["open_inventory"])
                inventory_minutes[model] += held
                free = round(state["free_usd"], 8)
                balances.setdefault(model, [free, free])
                balances[model] = [
                    min(free, balances[model][0]),
                    max(free, balances[model][1]),
                ]
            if CID in audit["unmatched_markets"]:
                unmatched.append(utc(tick * 60000))
            brenda_events.update(
                e["kind"] for e in audit["inputs"] if e.get("cid") == CID
            )
            records.update(r["kind"] for r in logs)


if __name__ == "__main__":
    print(
        json.dumps(
            {"market": market_hour(), "paper": {s: paper(s) for s in "ABV"}},
            indent=2,
            sort_keys=True,
        )
    )
