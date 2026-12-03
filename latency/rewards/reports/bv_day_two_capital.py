"""Reconcile each B/V balance throughout December 2 with bids at the UTC close."""

from collections import Counter, defaultdict
from contextlib import closing
import json
from hashlib import sha256
from math import fsum, isclose
from pathlib import Path

from pmlab.fees import market_rate
from latency.book_gate.part_b_net import transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.capture import ROOT, records
from latency.rewards.exit_depth import exit_books, value_position
from latency.rewards.quoter_receipt import HOME, account_home
from latency.rewards.quoter_selection import read_snapshot
from latency.rewards.quoter_store import unpack
from latency.run import DATA

START, END = 29936160, 29937600
BALANCE = (
    "free_usd",
    "locked_usd",
    "inventory_cost_usd",
    "paper_capital_limit_usd",
    "fills",
    "pairs_merged_shares",
    "pair_pnl_usd",
    "settlement_pnl_usd",
    "unknown_settlements",
)
POSITION = ("cid", "yes_shares", "no_shares", "cost_usd", "uncertain")


def account_day(name):
    opening = {}
    last_minute = None
    entries = Counter()
    with closing(read_only(account_home(HOME, name) / "paper.sqlite")) as db:
        rows = db.execute(
            "SELECT minute,audit,records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
            (START - 1, END),
        )
        for expected, (minute, audit, records) in enumerate(rows, START - 1):
            assert expected == minute
            last_minute = minute
            summary = unpack(audit)["summary"]
            if minute >= START:
                entries.update(r["kind"] for r in unpack(records))
            for model, account in summary.items():
                holdings = sorted(
                    tuple(p[k] for k in POSITION) for p in account["open_inventory"]
                )
                current = ([account[k] for k in BALANCE], holdings)
                if minute == START - 1:
                    opening[model] = current
                else:
                    assert current == opening[model], (name, model, minute)
    assert last_minute == END - 1 and not entries, (name, last_minute, entries)
    return summary


def closing_values(account, marks):
    positions = marks["positions"]
    known_cost = fsum(p["cost_usd"] for p in positions)
    assert isclose(known_cost, account["inventory_cost_usd"], abs_tol=1e-8)
    assert isclose(
        account["free_usd"] + account["locked_usd"], account["paper_capital_limit_usd"]
    )
    quantities = Counter()
    gross, basis, fees = [], [], []
    for p in positions:
        qty = p["yes_shares"] + p["no_shares"]
        if p["status"] == "uncertain_position":
            quantities["recorded_shares_in_uncertain_positions"] += qty
            continue
        quantities["shares_in_certain_positions"] += qty
        for leg in p["outcomes"].values():
            assert not (p["yes_shares"] and p["no_shares"]) and qty > 0
            priced = leg["priced_shares"]
            quantities["priced_shares"] += priced
            if priced:
                assert isclose(
                    priced, fsum(level["shares"] for level in leg["depth_used"])
                )
                gross.append(leg["priced_gross_proceeds_usd"])
                basis.append(p["cost_usd"] * priced / qty)
                fees.append(leg["priced_taker_fee_usd"])
    gross, basis = fsum(gross), fsum(basis)
    has_price = quantities["priced_shares"] > 0
    fee = fsum(fees) if has_price and None not in fees else None
    return dict(
        free=account["free_usd"],
        locked=account["locked_usd"],
        known_cost=known_cost,
        reserve_above_cost=account["locked_usd"] - known_cost,
        positions=dict(sorted(Counter(p["status"] for p in positions).items())),
        quantities=dict(quantities),
        covered_cost=basis,
        gross=gross if has_price else None,
        covered_fees=fee,
        gross_less_cost=gross - basis if has_price else None,
        net_less_cost=None if fee is None else gross - basis - fee,
    )


def common_positions(before, after):
    """Compare only lots whose full quantities had displayed bids at both closes."""
    by_cid = {p["cid"]: p for p in before["positions"] if p["status"] == "complete"}
    matched = []
    for p in after["positions"]:
        if p["status"] != "complete" or p["cid"] not in by_cid:
            continue
        old = by_cid[p["cid"]]
        assert all(old[k] == p[k] for k in ("cost_usd", "yes_shares", "no_shares"))
        matched.append((old, p))
    return dict(
        markets=len(matched),
        shares=fsum(p["yes_shares"] + p["no_shares"] for _, p in matched),
        original_cost=fsum(p["cost_usd"] for _, p in matched),
        opening_bid_value=fsum(old["gross_proceeds_usd"] for old, _ in matched)
        if matched
        else None,
        closing_bid_value=fsum(p["gross_proceeds_usd"] for _, p in matched)
        if matched
        else None,
    )


def received_books(watched, strict):
    """The sweep sealed 398 ms late. Verify that every input packet itself arrived before midnight."""
    tick = END - 1
    tape = ROOT / "minutes" / f"{tick}.jsonl.zst"
    seal = json.loads((ROOT / "slots" / f"{tick}.json").read_bytes())
    assert (
        tape.stat().st_size == seal["bytes"]
        and seal["finished_ms"] == END * 60_000 + 398
    )
    assert (
        sha256(tape.read_bytes()).hexdigest()
        == "fc992c55d3771dfb06e9a386909d3f4517caa39482e34dedb13d8cf4c0be5918"
    )
    rates = defaultdict(set)
    last = {}
    with records(tape) as packets:
        for p in packets:
            if p["type"] not in ("current", "multi", "gamma", "books"):
                continue
            assert tick * 60_000 <= p["sent_ms"] <= p["received_ms"] < END * 60_000
            last[p["type"]] = max(p["received_ms"], last.get(p["type"], 0))
            if p["type"] == "gamma":
                for market in p["markets"]:
                    cid = market["conditionId"]
                    rate = market_rate(market)
                    if cid in watched and rate is not None and 0 <= rate <= 1:
                        rates[cid].add(rate)
    assert set(last) == {"current", "multi", "gamma", "books"}
    snap = read_snapshot(tape, tick, seal["finished_ms"], watch=watched)
    books = dict(strict)
    for cid in watched:
        row = snap["markets"].get(cid, {})
        if "yes_book" in row and row["book_ms"] > books.get(cid, {}).get("book_ms", -1):
            books[cid] = dict(
                yes_book=row["yes_book"],
                no_book=row["no_book"],
                first_ms=row["book_first_ms"],
                book_ms=row["book_ms"],
                valid=row["book_valid"],
                source="received_before_seal",
            )
    return (
        books,
        {cid: next(iter(rs)) for cid, rs in rates.items() if len(rs) == 1},
        last,
    )


def report():
    account_days = {name: account_day(name) for name in ("B", "V")}
    watched = {
        p["cid"]
        for accounts in account_days.values()
        for account in accounts.values()
        for p in account["open_inventory"]
    }
    strict, fees = exit_books(ROOT, END, watched)
    before_seal, sweep_fees, last = received_books(watched, strict)
    result = {"last_inputs_ms": last}
    for name, accounts in account_days.items():
        saved = Path(__file__).with_name(f"paper-{name.lower()}-24h.json")
        first_day = json.loads(saved.read_bytes())["period_detail"]["exit_depth"]
        result[name] = {}
        for m, account in accounts.items():
            assert first_day[m]["as_of_ms"] == START * 60_000
            result[name][m] = {}
            # All held units predate this minute. There were no in-window fills.
            for label, books, tariffs in (
                ("registered", strict, fees),
                ("received", before_seal, sweep_fees),
            ):
                marks = {
                    "positions": [
                        value_position(
                            p, books.get(p["cid"]), tariffs.get(p["cid"]), None
                        )
                        for p in account["open_inventory"]
                    ]
                }
                detail = closing_values(account, marks)
                detail["priced_at_both_closes"] = common_positions(first_day[m], marks)
                result[name][m][label] = detail
    return result


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), indent=2, sort_keys=True))
