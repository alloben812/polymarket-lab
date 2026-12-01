"""Verify all 60 accounted minutes of the first shared empty hour, plus the following first minute."""

from collections import Counter
from contextlib import closing
from hashlib import sha256
from math import isclose
import json

from .first_shared_empty_hour import START
from .quoter import MINUTE
from .quoter_account import print_receipt, source as accounting_snapshot
from .quoter_selection import read_snapshot, score_resting, select_portfolio
from .quoter_store import unpack
from .quoter_variants import account_home, qualifies
from .roster_hour_receipt import ROOT, read_only, receipt as hour_receipt, utc


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(summary):
    return dict(markets=len(summary["open_inventory"]), cost_usd=round(summary["inventory_cost_usd"], 8),
                marked_pnl_usd=round(summary["inventory_mark_pnl_usd"], 8) if summary["inventory_mark_pnl_usd"] is not None else None,
                free_usd=round(summary["free_usd"], 8))



def first_minute_admission(rows, prior, actual):
    """Reconstruct each new reservation from carried holdings and the stamped ranking."""
    inventory = {r["cid"]: r for r in prior["open_inventory"]}
    held = prior["locked_usd"]
    expected = {r["cid"]: r for r in actual}
    reasons = {}
    for r in sorted(rows, key=lambda r: r["cid"] not in inventory):
        cid = r["cid"]
        holding = inventory.get(cid, {})
        cost = holding.get("cost_usd", 0.0)
        yes = holding.get("yes_shares", 0.0)
        no = holding.get("no_shares", 0.0)
        sides = [yes <= no + 1e-8, no <= yes + 1e-8]
        open_cost = sum(p * r["size"] for p, live in zip((r["yes_bid"], r["no_bid"]), sides) if live)
        reserve = max(r["size"], cost + open_cost)
        additional = reserve - cost
        if not r["eligible"]:
            why = "ineligible"
        elif cid in prior["uncertain_markets"]:
            why = "unresolved_prior_data"
        elif sum(sides) == 1 and not r["yes_only_inside" if sides[0] else "no_only_inside"]:
            why = "remaining_side_outside_band"
        elif held + additional > prior["paper_capital_limit_usd"] + 1e-8:
            why = "insufficient_free_capital"
        else:
            why = "quoted"
            held += additional
        check((why == "quoted") == (cid in expected), "inferred filter does not match actual quote")
        if cid in expected:
            check(expected[cid]["live"] == sides and isclose(expected[cid]["reserved_usd"], reserve, abs_tol=1e-8),
                  "published order reserve differs from inventory calculation")
        reasons[cid] = why
    check(set(expected).issubset(reasons), "quote outside committed candidates")
    return dict(counts=dict(Counter(reasons.values())), reasons_by_market=reasons)


def receipt():
    end = START + 60
    base = hour_receipt(ROOT, START)
    result = {k: v for k, v in base.items() if k != "accounts"}
    result["accounts"] = {}
    snapshots = {}
    first_rosters = {cid for r in base["accounts"].values() for cid in r["new_hour_first_minute"]["roster"]}
    public_books = accounting_snapshot(ROOT, end, first_rosters)["markets"]
    check(base["first_minute_probe"]["valid_pairs"] == 0, "expected the independent probe to have no valid pairs")
    result["public_first_minute_sha256"] = sha256((ROOT / "minutes" / f"{end}.jsonl.zst").read_bytes()).hexdigest()
    result["trade_tape_sealed_utc"] = {utc(t * MINUTE): utc(print_receipt(ROOT, t)["sealed_at_ms"]) for t in (end - 1, end)}
    for name, report in base["accounts"].items():
        closed = report["closed_hour"]
        check(closed["decisions"] == closed["accounted_minutes"] == closed["empty_roster_minutes"] == 60
              and all(not any(v.values()) for v in closed["models"].values()), "hour changed")
        path = account_home(ROOT / "quoter", name) / "paper.sqlite"
        with closing(read_only(path)) as db:
            stamp = db.execute("SELECT audit FROM accounted WHERE minute=?", (START - 1,)).fetchone()[0]
            before = unpack(stamp)["summary"]
            records = db.execute("SELECT minute,records,audit FROM accounted WHERE minute BETWEEN ? AND ? ORDER BY minute",
                                 (START, end)).fetchall()
            raw = db.execute("SELECT payload FROM decisions WHERE minute=?", (end,)).fetchone()[0]
        decision = unpack(raw)
        events = {"P": [], "O": []}
        end_hour = None
        missing_tape_matches = Counter()
        audit_hash = sha256()
        for tick, blob, proof in records[:-1]:
            a = unpack(proof)
            audit_hash.update(sha256(blob).digest() + sha256(proof).digest())
            missing_tape_matches[tick] = len(a["unmatched_markets"])
            for e in unpack(blob):
                events[e["model"]].append(e)
            end_hour = a["summary"]
        models = {}
        next_minute_logs = unpack(records[-1][1])
        for model, logs in events.items():
            marks = [r for r in logs if r["kind"] == "markout"]
            next_marks = [r for r in next_minute_logs if r["model"] == model]
            quotes = [r for r in next_marks if r["kind"] == "quote"]
            received = []
            for e in (r for r in next_marks if r["kind"] == "sample"):
                cid = e["cid"]
                book = public_books[cid]
                q, = [r for r in quotes if r["cid"] == cid]
                inputs, = [r for r in decision["rows"] if r["cid"] == cid]
                check(end * MINUTE <= book["book_first_ms"] <= book["book_ms"] == e["book_ms"] <= e["t_sample"]
                      and e["status"] == "known" and e["rate"] == inputs["rate"], "sample clock or committed rate differs")
                value = score_resting(book["yes_book"], inputs["size"], inputs["band_cents"],
                                      *q["prices"], *q["live"], quoted_size=q["size"])
                check(value["share"] == e["share"] and inputs["rate"] * value["share"] / 1440 == e["reward_usd"],
                      "raw sweep does not reproduce the first-minute sample")
                received.append(dict(cid=cid, pair_received_utc=utc(book["book_ms"]), age_ms=e["t_sample"]-book["book_ms"],
                                     raw_model_reward_usd=e["reward_usd"]))
            prior_inventory = {r["cid"]: r["cost_usd"] for r in end_hour[model]["open_inventory"]}
            additional = sum(q["reserved_usd"] - prior_inventory.get(q["cid"], 0) for q in quotes)
            # A simultaneous settlement would require separating its cash effect first.
            check(not any(r["kind"] == "settlement" and r["ts_ms"] == end * MINUTE for r in next_marks),
                  "settlement changed capital at new refresh")
            models[model] = dict(
                closed_hour_events=dict(Counter(r["kind"] for r in logs)),
                old_fill_markouts=[dict(fill_id=r["fill_id"], due_utc=utc(r["due_ms"]),
                                        horizon_minutes=r["horizon_min"], marked_pnl_usd=round(r["pnl_usd"], 8)
                                        if r["pnl_usd"] is not None else None) for r in marks],
                inventory_before_0900=inventory(before[model]), inventory_at_0959_end=inventory(end_hour[model]),
                raw_model_reward_change_in_hour=round(end_hour[model]["reward_raw_usd"] - before[model]["reward_raw_usd"], 12),
                next_minute_additionally_reserved_at_refresh_usd=round(additional, 8),
                next_minute_admission=first_minute_admission(decision["rows"], end_hour[model], quotes),
                next_minute_sweep_samples=received,
                next_minute_quotes=[dict(cid=r["cid"], outcome_sides=r["live"], size=r["size"], prices=r["prices"]) for r in quotes],
                next_minute_raw_model_sample_usd=sum(r["reward_usd"] for r in next_marks
                                                     if r["kind"] == "sample" and r["reward_usd"] is not None))
        stamp = report["new_hour_first_minute"]
        source = decision["source_minute"]
        if source is not None and source not in snapshots:
            raw_path = ROOT / "minutes" / f"{source}.jsonl.zst"
            snapshots[source] = read_snapshot(raw_path, source, end * MINUTE, families=True)
        if source is not None:
            snap = snapshots[source]
            subset = {cid: r for cid, r in snap["markets"].items() if name == "A" or qualifies(r, name)}
            chosen = select_portfolio({"markets": subset}) if snap["list_complete"] else []
            if stamp["state"] == "sealed":
                check([r["cid"] for r in chosen] == stamp["roster"], "published predecision input yields another roster")
            stamp.update(source_list_complete=snap["list_complete"], eligible_in_source=sum(r["eligible"] for r in subset.values()),
                         source_finished_utc=utc(snap["completed_ms"]),
                         source_minute_sha256=sha256((ROOT / "minutes" / f"{source}.jsonl.zst").read_bytes()).hexdigest(),
                         selected_market_slugs={cid: snap["markets"][cid]["slug"] for cid in stamp["roster"]})
        result["accounts"][name] = dict(closed_hour=closed, first_minute=stamp, models=models,
                                        unmatched_market_minutes=sum(missing_tape_matches.values()),
                                        sha256_of_ordered_closed_hour_ledger_audits=audit_hash.hexdigest())
    return result


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
