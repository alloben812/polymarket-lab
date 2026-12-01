"""Reconcile the first prior-read football hour with the 44-hour checkpoint."""

import csv
from hashlib import sha256
import json

from ..report import (
    DATA,
    SOURCE,
    deciding_orders,
    qualifying_orders,
    ruling_diagnostics,
)
from .hours_21_23 import audit


PREFIX44 = "e4330d0a3b684bc420fdf53f10d7d41ac5a0c1c49b3bc290810208bfe8fd4648"
PREFIX49 = "3bcddbfb3c8c971cf783918f994bfb1fd518466f01bd9e600730db79a4b82acc"


def report():
    result = audit(previous=44, previous_sha=PREFIX44, through=49, through_sha=PREFIX49)
    root = DATA / "round1_fade"
    order = (SOURCE / "fresh_hours.txt").read_text().splitlines()
    prefix = sha256()
    hours = []
    for h in order[:49]:
        raw = (root / "hours" / (h + ".json")).read_bytes()
        prefix.update(sha256(raw).digest())
        hours.append(json.loads(raw))
    if prefix.hexdigest() != PREFIX49:
        raise ValueError("Football receipts changed since the prefix check")
    last = hours[-1]
    if any(h["events"] or h["in_sample_events"] for h in hours[44:48]):
        raise ValueError("Unexpected additional event in hours 45–48")
    previous_holdout, _ = ruling_diagnostics(hours[:44], order)
    result["previous_without_known_prior_reads"] = previous_holdout

    roster = (root / "catalog" / (last["catalog_sha256"] + ".csv")).read_bytes()
    if sha256(roster).hexdigest() != last["catalog_sha256"]:
        raise ValueError("Frozen market roster changed")
    contracts = {r["cid"]: r for r in csv.DictReader(roster.decode().splitlines())}
    prior_matches = {m["match_id"] for h in hours[:-1] for m in h["matches"]}
    fills = []
    for row in deciding_orders(
        qualifying_orders(last["events"], set(last["missing_outcomes"]))
    ):
        if not row["filled"]:
            continue
        (other,) = (
            r
            for r in last["events"]
            if (r["market_id"], r["t0_ms"], r["delay_s"], r["side"], r["stake_usd"])
            == (row["market_id"], row["t0_ms"], 5, row["side"], 500)
        )
        contract = contracts[row["market_id"]]
        if (
            contract["event"] != row["match_id"]
            or contract["outcome0"] != "Yes"
            or row["winner"] not in (0, 1)
        ):
            raise ValueError("Event or binary token labels disagree")
        fills.append(
            dict(
                market=contract["slug"],
                cid=row["market_id"],
                token="Yes" if row["side"] == 0 else "No",
                winner="Yes" if row["winner"] == 0 else "No",
                match=row["match_id"],
                match_in_previous_rosters=row["match_id"] in prior_matches,
                t0_ms=row["t0_ms"],
                best_ask=row["best_ask"],
                average_price=row["average_price"],
                shares=row["shares"],
                cost=row["cost"],
                fee=row["fee"],
                shares_at_500=other["shares"],
                cost_at_500=other["cost"],
                bbo_agreed=row["bbo_checked"] and row["bbo_match"],
                v_hold=row["v_hold"],
                v_exit10=row["v_exit10"],
            )
        )
    result["hour_49"] = dict(
        prior_read_sources=last["prior_read_sources"],
        fills=sorted(fills, key=lambda r: r["t0_ms"]),
    )
    return result


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
