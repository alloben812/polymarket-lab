"""Reconcile the B/V paper capital and hourly admissions for December 3 UTC."""

from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from hashlib import sha256
import json

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.exit_depth import report_exit_depth
from latency.rewards.quoter import HOME
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_engine import locked, market
from latency.rewards.quoter_probe import read_receipt
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import account_home, qualifies, verify_decision
from latency.rewards.selection_capital import report as capital_report
from .bv_day_two_capital import BALANCE, POSITION, closing_values
from .paper_bv_day2_decisions import placement_states

START, END = 29937600, 29939040
SQL = """
SELECT d.minute,d.observed_ms,d.reason,d.payload,a.audit,a.records
FROM decisions d JOIN accounted a USING(minute)
WHERE d.minute>=? AND d.minute<? ORDER BY d.minute
"""


def inventory(account):
    rows = sorted(tuple(p[k] for k in POSITION) for p in account["open_inventory"])
    return [account[k] for k in BALANCE], rows


def decisions(db, name, start, end, probes, group):
    opening = unpack(
        db.execute(
            "SELECT audit FROM accounted WHERE minute=?", (start - 1,)
        ).fetchone()[0]
    )["summary"]
    fixed = {m: inventory(s) for m, s in opening.items()}
    states, coverage, markets, inputs, families = (
        Counter(),
        Counter(),
        set(),
        {},
        Counter(),
    )
    event_counts = defaultdict(Counter)
    hourly_first = {}
    required = defaultdict(Counter)
    held = {p["cid"] for a in opening.values() for p in a["open_inventory"]}
    sides = Counter()
    proof = sha256()
    source_bounds = {}
    minutes = 0
    for tick, observed, reason, raw, audit, records in db.execute(SQL, (start, end)):
        assert tick == start + minutes
        minutes += 1
        d = verify_decision(db, tick, raw, observed, reason, name)
        assert max(observed, d["evaluated_ms"]) < tick * 60_000
        hour = tick - tick % 60
        selected = set(d["roster"])
        assert len(selected) == len(d["roster"]) and d["ranked_minute"] == hour
        markets.update(selected)
        coverage[reason] += 1
        source_bounds.setdefault(reason, [tick, tick])[1] = tick
        if reason == "missing_recent_book" and selected:
            coverage["retained_roster_minutes_without_source"] += 1
            coverage["retained_market_minutes_without_source"] += len(selected)
        minute_orders = placement_states(tick, selected, records)
        for cid, samples in minute_orders.items():
            for label in ("A+B+V", "B+V") if name in "BV" else ("A+B+V",):
                group[label][tick, cid].update(samples)
        if name == "A":
            continue
        assert d["strategy"] == name and set(d["selection_inputs"]) == selected
        assert inputs.setdefault(hour, d["selection_inputs"]) == d["selection_inputs"]
        proof.update(f"{tick}/{observed}/{reason}/".encode() + sha256(raw).digest())
        if tick == hour:
            hourly_first[tick] = sorted(selected)
            # Every candidate in these hours was new to both model portfolios.
            assert selected.isdisjoint(held)
            assert {row["cid"] for row in d["rows"]} == selected
            for row in d["rows"]:
                fresh = market()
                fresh["order"] = dict(
                    size=row["size"],
                    prices=[row["yes_bid"], row["no_bid"]],
                    live=[True, True],
                )
                required[hour][locked(fresh)] += 1
            assert all(qualifies(p, name) for p in inputs[hour].values())
            for p in inputs[hour].values():
                families[p["family"]] += 1
                if name == "V":
                    sides["YES <= 0.10" if p["mid"] <= 0.10 else "YES >= 0.90"] += 1
        rows = {r["cid"]: r for r in d["rows"]}
        assert len(rows) == len(d["rows"]) and rows.keys() <= selected
        if reason == "missing_recent_book":
            assert not rows and d["source_minute"] is None
        else:
            assert reason == "sealed" and d["source_finished_ms"] <= d["evaluated_ms"]
        for cid in selected:
            row = rows.get(cid)
            if not row:
                states["missing_row"] += 1
                continue
            assert 0 <= tick * 60_000 - row["book_ms"] <= 120_000
            if row["eligible"]:
                assert row["mid"] is not None
                states["eligible"] += 1
                if tick not in probes:
                    rc = read_receipt(HOME, tick)
                    probes[tick] = (
                        set(rc["markets"])
                        if rc and rc["status"] in ("complete", "partial")
                        else set()
                    )
                coverage["eligible_with_30s_pair"] += cid in probes[tick]
            else:
                states["no_mid" if row["mid"] is None else "priced_rejected"] += 1
        a = unpack(audit)
        coverage["public_tape_available"] += a["public_prints_available"]
        for e in unpack(records):
            event_counts[e["model"]][e["kind"]] += 1
        closing_accounts = a["summary"]
        assert all(inventory(s) == fixed[m] for m, s in closing_accounts.items()), (
            tick,
            name,
        )
    assert minutes == end - start, (name, minutes)
    result = dict(
        minutes=minutes,
        coverage=coverage,
        decision_reason_first_last=source_bounds,
        selected_markets=len(markets),
    )
    if name == "A":
        return result
    assert not event_counts, (name, event_counts)
    campaign = json.loads((account_home(HOME, name) / "campaign.json").read_bytes())[
        "start_minute"
    ]
    rank = capital_report(db, start, end, campaign_start=campaign, variant=name)
    picks = []
    for row in rank["calendar_selections"]:
        hour = row["minute"]
        if row["roster"] is None:
            assert row["status"] == "missing_recent_book" and not hourly_first[hour]
        else:
            assert sorted(row["roster"]) == hourly_first[hour]
        picks.append(
            dict(
                utc_hour=(hour - start) // 60,
                markets=hourly_first[hour],
                new_market_reserve_counts=required[hour],
                status=row["status"],
                models={
                    m: dict(Counter(v.values()))
                    for m, v in row.get("outcomes", {}).items()
                },
            )
        )
    marks = report_exit_depth(HOME.parent, closing_accounts, end)
    result.update(
        selection=rank["models"],
        hours=picks,
        market_minutes=states,
        hourly_families=families,
        V_hourly_band=sides,
        decision_sha256=proof.hexdigest(),
        ledger_events=event_counts,
        shortfall_usd={
            m: {
                need: round(need - a["free_usd"], 8)
                for need in sorted(set().union(*(r.keys() for r in required.values())))
            }
            for m, a in closing_accounts.items()
        },
        capital={m: closing_values(a, marks[m]) for m, a in closing_accounts.items()},
    )
    return result


def report(start=START, end=END):
    group = {label: defaultdict(set) for label in ("A+B+V", "B+V")}
    probes = {}
    with ExitStack() as stack:
        dbs = {
            n: stack.enter_context(
                closing(read_only(account_home(HOME, n) / "paper.sqlite"))
            )
            for n in "ABV"
        }
        for db in dbs.values():
            db.execute("BEGIN")
        result = {
            n: decisions(db, n, start, end, probes, group) for n, db in dbs.items()
        }
        breadth = Counter()
        for minute, full, blob in dbs["A"].execute(
            "SELECT minute,list_complete,totals FROM breadth WHERE minute>=? AND minute<? ORDER BY minute",
            (start, end),
        ):
            assert minute == start + breadth["ledger_minutes"]
            breadth["ledger_minutes"] += 1
            totals = unpack(blob)
            if not totals:
                assert not full
                breadth["minutes_without_counts"] += 1
                continue
            assert totals["listed"] == totals["scored"] + totals["unknown"]
            breadth.update(
                minutes_with_counts=1,
                full_listing_minutes=full,
                observed_empty_listing_minutes=bool(full and totals["listed"] == 0),
                listed=totals["listed"],
                score_known=totals["scored"],
                score_unknown=totals["unknown"],
            )
        assert breadth["ledger_minutes"] == end - start
        result["A_breadth_same_calendar_period"] = breadth
    groups = {n: [set(r["markets"]) for r in result[n]["hours"]] for n in ("B", "V")}
    b_all = set.union(*groups["B"])
    v_all = set.union(*groups["V"])
    result["B_V_overlap"] = dict(
        distinct_together=len(b_all | v_all),
        distinct_in_both=len(b_all & v_all),
        same_hour_inclusions=sum(
            len(b & v) for b, v in zip(groups["B"], groups["V"], strict=True)
        ),
    )
    terminal = json.loads((HOME.parent / "slots" / f"{end - 1}.json").read_bytes())
    assert terminal["minute"] == end - 1
    probe = read_receipt(HOME, end - 1)
    result["final_minute_sources"] = dict(
        minute=end - 1,
        slot=terminal.get("reason"),
        raw=(HOME.parent / "minutes" / f"{end - 1}.jsonl.zst").exists(),
        probe=probe["status"] if probe else None,
        tape=print_receipt(HOME.parent, end - 1) is not None,
    )
    result["window"] = [start, end]
    result["unique_market_minutes"] = {
        k: Counter("+".join(sorted(v)) if v else "no_quote" for v in rows.values())
        for k, rows in group.items()
    }
    return result


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
