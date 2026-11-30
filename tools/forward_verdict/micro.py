"""Offline checks of the live micro-stage against its paired paper decisions (leads 1–3)."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
import math
import statistics

from pmlab.stats import ratio_cluster

DAY = 86_400_000
# Required fills, allowed days, stake, simultaneous, per cluster, S, final realised loss
LIMITS = {
    1: (60, 45, 10, 1, 1, 25, 15),
    2: (150, 120, 5, 6, 2, 30, 25),
    3: (100, 75, 10, 2, 2, 30, 20),
}


def dec(value):
    v = Decimal(str(value))
    if not v.is_finite():
        raise ValueError("Non-finite monetary evidence")
    return v


def criterion(actual, relation, threshold):
    op = {
        "<=": lambda a, b: a <= b,
        ">=": lambda a, b: a >= b,
        "==": lambda a, b: a == b,
    }
    return {
        "value": actual,
        "relation": relation,
        "threshold": threshold,
        "result": "PASS"
        if actual is not None and op[relation](actual, threshold)
        else "FAIL",
    }


def filled(r):
    return r["status"] == "filled"


def evaluate(lead, rows, start, as_of, initial_paper, continued, book_check):
    required, days, stake, open_cap, cluster_cap, stop_cap, realised_cap = LIMITS[lead]
    end = start + days * DAY
    cutoff = min(end, as_of)
    statuses, blocked = Counter(), Counter()
    pairs = {"live": {}, "twin": {}}
    outcomes = {}
    for r in rows:
        if r["type"] == "outcome" and r.get("known_at_ms", r["resolved_ms"]) <= as_of:
            key = r["market"]
            if key in outcomes and r != outcomes[key]:
                if (r["winner_token"], r["resolved_ms"]) != (
                    outcomes[key]["winner_token"],
                    outcomes[key]["resolved_ms"],
                ):
                    raise ValueError("Conflicting official settlement")
            outcomes[key] = r
        if (
            r["type"] != "decision"
            or r["stage"] not in pairs
            or r["lead"] != lead
            or not start <= r["t_d"] <= cutoff
        ):
            continue
        dest = pairs[r["stage"]]
        if r["id"] in dest:
            raise ValueError("Duplicate paired decision")
        dest[r["id"]] = r

    positions = []
    stops = []
    errors = []
    fill_times, deltas, price_diffs = [], [], []
    twin_fills = 0
    blocked_twin_fills = 0
    submitted = 0
    sample_end = cutoff
    for match_id, twin in pairs["twin"].items():
        if match_id not in pairs["live"] and twin["status"] in {
            "filled",
            "missed",
            "below_min",
        }:
            raise ValueError("Eligible twin has no live decision")
    for r in sorted(
        pairs["live"].values(), key=lambda x: (x["t_d"], x["market"], x["id"])
    ):
        if len(positions) >= required:
            break
        td = r["t_d"]
        twin = pairs["twin"].get(r["id"])
        statuses[r["status"]] += 1
        if r["status"] in {"not_by_price", "not_by_book"}:
            continue
        if r["status"] not in {"filled", "missed", "below_min", "blocked_cap"}:
            raise ValueError("Unknown live decision status")
        if not twin or any(
            r[k] != twin[k] for k in ("market", "token", "cluster", "t_d", "limit")
        ):
            raise ValueError("Missing or mismatched twin")
        if twin["status"] not in {"filled", "missed", "below_min"}:
            raise ValueError("Invalid twin execution status")
        delta = dec(twin["delta_s"])
        if (lead == 1 and delta < 1) or (lead in (2, 3) and delta != 2):
            raise ValueError("Invalid twin delay")
        if dec(r["limit"]) <= 0 or dec(r["limit"]) > 1:
            raise ValueError("Invalid limit")
        for execution in (r, twin):
            if filled(execution) and not 0 < dec(execution["avg_px"]) <= dec(
                execution["limit"]
            ):
                raise ValueError("Execution price outside recorded limit")
        if (
            lead == 2
            and datetime.fromtimestamp(
                r["event_start_ms"] / 1000, timezone.utc
            ).weekday()
            >= 5
        ):
            errors.append({"id": r["id"], "why": "weekend_event"})
        if lead == 3 and (filled(r) or filled(twin)):
            for decision in (r, twin):
                if filled(decision) and book_check(decision):
                    errors.append(
                        {
                            "id": r["id"],
                            "why": "invalid_trigger_book",
                            "stage": decision["stage"],
                        }
                    )
        if r["status"] == "blocked_cap":
            if not r.get("cap"):
                raise ValueError("Missing limit for blocked decision")
            blocked[r["cap"]] += 1
            blocked_twin_fills += int(filled(twin))
            continue
        twin_fills += int(filled(twin))
        resolved_before = [
            p for p in positions if p["resolved"] is not None and p["resolved"] <= td
        ]
        closed_net = sum(p["net"] for p in resolved_before)
        opens = [p for p in positions if p["resolved"] is None or p["resolved"] > td]
        if (
            len(opens) >= open_cap
            or sum(p["cluster"] == r["cluster"] for p in opens) >= cluster_cap
            or -closed_net + sum(p["cost"] for p in opens) + stake > stop_cap
        ):
            errors.append({"id": r["id"], "why": "exposure_cap"})
        submitted += 1
        if not filled(r):
            continue
        if r["matched_ms"] > cutoff:
            # Unknown or outside the observation window; retain the decision and the twin.
            continue
        if any(p["market"] == r["market"] for p in positions):
            errors.append({"id": r["id"], "why": "duplicate_market"})
        shares, price = dec(r["shares"]), dec(r["avg_px"])
        if shares * price > stake + Decimal("0.000001"):
            errors.append({"id": r["id"], "why": "stake_exceeded"})
        if shares <= 0 or not 0 < price < 1 or dec(r["fee_rate"]) < 0:
            raise ValueError("Invalid matched size, price or fee rate")
        cost = dec(r["usdc_size"])
        fee = cost - shares * price
        if cost <= 0 or abs(dec(r["cost_usd"]) - cost) > Decimal("0.000001") or fee < 0:
            raise ValueError("Invalid actual debit")
        expected_fee = dec(r["fee_rate"]) * price * (1 - price) * shares
        diff = abs(fee - expected_fee)
        when = r["matched_ms"]
        if not td <= r["sent_ms"] <= when <= as_of:
            raise ValueError("Invalid live fill clock")
        if diff > Decimal("0.001") or diff > abs(expected_fee) * Decimal("0.02"):
            stops.append({"time_ms": when, "kind": "fee_discrepancy", "id": r["id"]})
        fill_times.append((when - r["sent_ms"]) / 1000)
        deltas.append(float(twin["delta_s"]))
        if filled(twin):
            price_diffs.append(price - dec(twin["avg_px"]))
        o = outcomes.get(r["market"])
        if o and o["resolved_ms"] < when:
            raise ValueError("Contract resolved before live fill")
        positions.append(
            {
                "market": r["market"],
                "cluster": r["cluster"],
                "cost": cost,
                "resolved": o and o.get("known_at_ms", o["resolved_ms"]),
                "lost": o and o["winner_token"] != r["token"],
                "net": (shares if o["winner_token"] == r["token"] else 0) - cost
                if o
                else None,
            }
        )
        if len(positions) == required:
            sample_end = when

    closed = sorted(
        (p for p in positions if p["resolved"] is not None), key=lambda p: p["resolved"]
    )
    losses = 0
    net = Decimal(0)
    clusters = defaultdict(list)
    for p in closed:
        losses += int(p["lost"])
        net += p["net"]
        clusters[p["cluster"]].append(float(p["net"]))
        if lead in (1, 3) and losses == 2 and p["lost"]:
            stops.append({"time_ms": p["resolved"], "kind": "second_loss"})
        if -net >= realised_cap and not any(
            s["kind"] == "realised_loss" for s in stops
        ):
            stops.append({"time_ms": p["resolved"], "kind": "realised_loss"})
    stops.sort(key=lambda s: s["time_ms"])
    est, se, t = ratio_cluster(
        [sum(v) for v in clusters.values()], [len(v) for v in clusters.values()]
    )
    paired_latency = (
        statistics.median(lag - delta for lag, delta in zip(fill_times, deltas))
        if deltas
        else None
    )
    ratio = len(positions) / twin_fills if twin_fills else None
    slippage = float(sum(price_diffs) / len(price_diffs)) if price_diffs else None
    delay = statistics.median(fill_times) if fill_times else None
    pstats = continued.get("stats", {})
    paper_mean = pstats.get("mean_usd")
    guard = {
        "volume": criterion(len(positions), ">=", required),
        "all_resolved": criterion(len(closed), "==", len(positions)),
        "execution_fraction_vs_twin": criterion(ratio, ">=", 0.8),
        "mean_extra_price": criterion(slippage, "<=", 0.005),
        "median_fill_latency_minus_paired_delta_s": criterion(paired_latency, "<=", 0),
        "fee_or_cash_stops": criterion(len(stops), "==", 0),
        "invalid_execution_conditions": criterion(len(errors), "==", 0),
        "initial_paper_pass": criterion(initial_paper.get("verdict"), "==", "да"),
        "continued_paper_pass": criterion(continued.get("verdict"), "==", "да"),
        "live_mean_vs_continued_paper_minus_2se": criterion(
            est if math.isfinite(est) else None,
            ">=",
            paper_mean - 2 * se
            if paper_mean is not None and math.isfinite(se)
            else float("inf"),
        ),
    }
    if not math.isfinite(guard["live_mean_vs_continued_paper_minus_2se"]["threshold"]):
        guard["live_mean_vs_continued_paper_minus_2se"]["threshold"] = None
    if lead in (1, 3):
        guard["live_losses"] = criterion(losses, "<=", 1)
    verdict = "идёт"
    if stops or errors:
        verdict = "нет"
    elif len(positions) < required and as_of >= end:
        verdict = "слишком редко"
    elif len(positions) >= required and len(closed) == len(positions):
        if continued.get("verdict") == "идёт" and initial_paper.get("verdict") == "да":
            verdict = "идёт"
        elif continued.get("verdict") == "пауза":
            verdict = "пауза"
        else:
            verdict = (
                "да" if all(g["result"] == "PASS" for g in guard.values()) else "нет"
            )
    decided_at = None
    if verdict == "слишком редко":
        decided_at = end
    elif stops:
        decided_at = stops[0]["time_ms"]
    elif verdict in {"да", "нет"}:
        decided_at = max([sample_end] + [p["resolved"] for p in closed])
        if (
            not errors
            and continued.get("last_included_outcome_known_at_ms") is not None
        ):
            decided_at = max(decided_at, continued["last_included_outcome_known_at_ms"])
    return {
        "verdict": verdict,
        "verdict_at_ms": decided_at,
        "sample_cutoff_ms": sample_end,
        "status_counts": dict(statuses),
        "median_fill_latency_s": delay,
        "median_model_delta_s": statistics.median(deltas) if deltas else None,
        "blocked_cap": dict(blocked),
        "submitted": submitted,
        "twin_filled": twin_fills,
        "blocked_twin_filled": blocked_twin_fills,
        "filled": len(positions),
        "settled": len(closed),
        "clusters": len(clusters),
        "days": max(0, (sample_end - start) // DAY),
        "losses": losses,
        "sum_net_usd": float(net),
        "mean": est if math.isfinite(est) else None,
        "se": se if math.isfinite(se) else None,
        "t": t if math.isfinite(t) else None,
        "lower90": est - 1.2816 * se if math.isfinite(se) else None,
        "criteria": guard,
        "checkpoints": [],
        "stops": stops,
        "violations": errors,
    }
