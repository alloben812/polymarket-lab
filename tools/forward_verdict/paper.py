"""Offline paper verdicts for leads 1–3 in forward-tests.md 1.3.

The caller authenticates the journal, version/epoch, clock coverage and rule-change
history. A decision's fill is observed at t_d + delta_s. The protocol indexes
tickets and window membership by decision time t_d. Outcomes are never inferred.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from zoneinfo import ZoneInfo

from pmlab.stats import ratio_cluster

DAY_MS = 86_400_000
D = Decimal
# Minimum number of fills, independent clusters and complete UTC days.
VOLUME = {1: (150, 150, 28), 2: (420, 100, 42), 3: (270, 120, 42)}
MIN_MEAN = {1: D(".205"), 2: D(".344"), 3: D(".135")}
MAX_LOSSES = {1: 2, 3: 3}
COMMON_STATUSES = ("filled", "missed", "below_min", "not_by_price")


def _number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite decimal")
    try:
        number = D(str(value))
        if number.is_finite() and math.isfinite(float(number)):
            return number
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        pass
    raise ValueError(f"{name} must be a finite decimal")


def _ms(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer in milliseconds")
    return value


def _identifier(row, name):
    value = row.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def _utc(ms):
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _stamp(ms):
    return {"at_ms": ms, "at_utc": _utc(ms)}


def _levels(book, side):
    """Parse the complete logged side. Select best by price even for reversed ladders."""
    if not isinstance(book, dict):
        raise ValueError("book must contain bids and asks")
    levels = book.get(side)
    if not isinstance(levels, list) or not 1 <= len(levels) <= 10:
        raise ValueError(f"{side} must contain 1 to 10 levels")
    parsed = {}
    for level in levels:
        if isinstance(level, dict):
            price, size = level.get("price"), level.get("size")
        elif isinstance(level, (list, tuple)) and len(level) == 2:
            price, size = level
        else:
            raise ValueError(f"invalid {side} level")
        price, size = _number(price, "level price"), _number(size, "level size")
        if not 0 <= price <= 1 or size <= 0 or price in parsed:
            raise ValueError(f"invalid or duplicate {side} price level")
        parsed[price] = size
    return parsed


def book_violations(row: dict) -> list[str]:
    """Independently check both trigger books for a filled lead-3 decision in any stage.

    books maps the two token IDs to {bids,asks}. Level sizes are SHARES. The
    trigger-size scalar is USD. Missing evidence is recorded as a violation.
    All protocol price and size boundaries use decimal comparisons.
    """
    books = row.get("books")
    token = row.get("token")
    if not isinstance(books, dict) or len(books) != 2 or token not in books:
        return ["two trigger books including the selected token are required"]
    tops = {}
    reasons = []
    for side_token, book in books.items():
        try:
            asks, bids = _levels(book, "asks"), _levels(book, "bids")
            ask, bid = min(asks), max(bids)
            if bid > ask:
                raise ValueError("crossed trigger book")
            tops[side_token] = (bid, ask, ask * asks[ask])
        except ValueError as exc:
            reasons.append(f"{side_token}: {exc}")
    if reasons:
        return reasons
    bid, ask, size_usd = tops[token]
    other_bid, other_ask, _ = next(top for other, top in tops.items() if other != token)
    if bid + ask <= other_bid + other_ask:
        reasons.append("selected token does not have the strictly higher midpoint")
    if not D(".95") <= ask < D(".98"):
        reasons.append("best ask outside [0.95, 0.98)")
    if size_usd < 10:
        reasons.append("less than 10 USD at best ask")
    if bid < ask - D(".03"):
        reasons.append("best bid below best ask minus 0.03")
    for name, derived in (("ask_at_trigger", ask), ("bid_at_trigger", bid),
                          ("ask_size_usd_at_trigger", size_usd)):
        try:
            recorded = _number(row.get(name), name)
            # USD sizes may have been recorded as a binary-float product. Never
            # relax the actual 10 USD threshold, or any protocol price boundary.
            tolerance = D("0.000000001") if name == "ask_size_usd_at_trigger" else 0
            if name == "ask_size_usd_at_trigger" and recorded < 10:
                reasons.append("recorded trigger size below 10 USD")
            if abs(recorded - derived) > tolerance:
                reasons.append(f"{name} differs from trigger book")
        except ValueError as exc:
            reasons.append(str(exc))
    return reasons


def _execution_ms(row, lead):
    delta = _number(row.get("delta_s"), "delta_s")
    if (lead == 1 and delta < 1) or (lead != 1 and delta != 2):
        raise ValueError(f"incorrect delta_s for lead {lead}: {row['id']}")
    return row["t_d"] + int((delta * 1000).to_integral_value(rounding=ROUND_CEILING))


def _check_fee(row, lead, shares, avg, limit, fee):
    if row.get("fee_rate") is None and row.get("epoch", 0) != 0:
        raise ValueError("paper fill after restart requires its effective fee_rate")
    rate = _number(row.get("fee_rate", ".05" if lead == 1 else ".01"), "fee_rate")
    if not 0 <= rate <= 1:
        raise ValueError("invalid fee_rate")
    principal = shares * avg
    # From fee = rate * sum(q*p*(1-p)) and p <= limit, obtain the lower
    # bound. Concavity at the recorded quantity-weighted average gives the upper.
    low = rate * principal * (1 - limit)
    high = rate * principal * (1 - avg)
    rounding = D(".00005")  # Half a 5-decimal fee unit per level of a 10-level snapshot.
    if "fill_levels" in row:
        levels = row["fill_levels"]
        if not isinstance(levels, list) or not levels:
            raise ValueError("fill_levels must list the actual execution levels")
        quantity = notional = expected_fee = D(0)
        for level in levels:
            if isinstance(level, dict):
                px, size = level.get("price"), level.get("size")
            elif isinstance(level, (list, tuple)) and len(level) == 2:
                px, size = level
            else:
                raise ValueError("invalid execution level")
            px, size = _number(px, "execution price"), _number(size, "execution shares")
            if not 0 < px <= limit or size <= 0:
                raise ValueError("execution level exceeds limit or has invalid size")
            quantity += size
            notional += size * px
            expected_fee += size * px * (1 - px) * rate
        if abs(quantity - shares) > D(".000001") or abs(notional - principal) > D(".000001"):
            raise ValueError(f"execution levels inconsistent with shares/avg_px: {row['id']}")
        low = high = expected_fee
        rounding = D(".000005") * len(levels)
    if not low - rounding <= fee <= high + rounding:
        raise ValueError(f"fee_usd inconsistent with execution at recorded fee rate: {row['id']}")


def _fill(row, lead):
    shares = _number(row.get("shares"), "shares")
    avg = _number(row.get("avg_px"), "avg_px")
    fee = _number(row.get("fee_usd"), "fee_usd")
    cost = _number(row.get("cost_usd"), "cost_usd")
    if shares <= 0 or not 0 < avg <= 1 or fee < 0 or cost <= 0:
        raise ValueError(f"invalid filled economics: {row['id']}")
    limit = _number(row.get("limit"), "limit")
    if not 0 < limit <= 1 or avg > limit:
        raise ValueError(f"average price exceeds order limit or invalid limit: {row['id']}")
    if ((lead == 1 and not D(".97") <= limit <= D(".98"))
            or (lead == 2 and limit != D(".95"))
            or (lead == 3 and limit != _number(row["ask_at_trigger"], "ask_at_trigger"))):
        raise ValueError(f"order limit inconsistent with lead {lead}: {row['id']}")
    tolerance = D("0.000001")  # Agreement of the recorded USD scalars to a microdollar.
    principal = shares * avg
    if abs(cost - principal - fee) > tolerance or principal > 10 + tolerance:
        raise ValueError(f"cost or 10 USD ticket inconsistent with execution: {row['id']}")
    _check_fee(row, lead, shares, avg, limit, fee)
    cluster = _identifier(row, "cluster")
    if lead == 1 and cluster != row["market"]:
        raise ValueError("lead 1 cluster must be its market")
    if lead == 3:
        try:
            asset, et_day = cluster.rsplit(" ", 1)
            if not asset.strip() or date.fromisoformat(et_day).isoformat() != et_day:
                raise ValueError
        except ValueError:
            raise ValueError("lead 3 cluster must be 'asset YYYY-MM-DD' (endDate ET)") from None
        if "end_ms" in row:
            end = _ms(row["end_ms"], "end_ms")
            if datetime.fromtimestamp(end / 1000, ZoneInfo("America/New_York")).date().isoformat() != et_day:
                raise ValueError("lead 3 cluster date disagrees with end_ms in New York")
    return shares, cost


def _journal(lead, rows, start, as_of):
    decisions, outcomes, resumes = [], {}, []
    ids = set()
    statuses = COMMON_STATUSES + (("not_by_book",) if lead == 3 else ())
    for row in rows:
        typ = row.get("type")
        if row.get("lead", lead) != lead:
            continue
        if typ == "decision":
            if row.get("stage") != "paper":
                continue
            td = _ms(row.get("t_d"), "t_d")
            if not start <= td <= as_of:
                continue
            rid = _identifier(row, "id")
            _identifier(row, "market")
            if rid in ids or row.get("status") not in statuses:
                raise ValueError(f"duplicate decision id or invalid paper status: {rid}")
            ids.add(rid)
            decisions.append(row)
        elif typ == "outcome":
            resolved = _ms(row.get("resolved_ms"), "resolved_ms")
            known = _ms(row.get("known_at_ms", resolved), "known_at_ms")
            if known < resolved:
                raise ValueError("outcome cannot be known before resolution")
            if known > as_of:
                continue
            market = _identifier(row, "market")
            winner = _identifier(row, "winner_token")
            if market in outcomes:
                previous_winner, previous_resolved, previous_known = outcomes[market]
                if (winner, resolved) != (previous_winner, previous_resolved):
                    raise ValueError(f"conflicting official outcomes for {market}")
                known = min(known, previous_known)
            outcomes[market] = winner, resolved, known
        elif typ == "season_resume" and lead == 2:
            when = _ms(row.get("ts_ms"), "season_resume.ts_ms")
            if start <= when <= as_of:
                resumes.append(when)
    if len(resumes) > 1:
        raise ValueError("seasonal continuation must be recorded once")
    # Python's stable sort preserves journal order for identical t_d.
    return sorted(decisions, key=lambda row: row["t_d"]), outcomes, resumes, statuses


def _criterion(value, operator, target):
    passed = value is not None and (
        (operator == ">=" and value >= target)
        or (operator == ">" and value > target)
        or (operator == "<=" and value <= target)
        or (operator == "==" and value == target)
    )
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(target, Decimal):
        target = float(target)
    return {"value": value, "operator": operator, "threshold": target, "result": "PASS" if passed else "FAIL"}


def _stats(settled):
    amounts = defaultdict(list)
    for row, won, net, known in settled:
        amounts[row["cluster"]].append(net)
    totals = [sum(nets, D(0)) for nets in amounts.values()]
    counts = [len(nets) for nets in amounts.values()]
    estimate, se, t = ratio_cluster([float(x) for x in totals], counts)
    total = sum(totals, D(0))
    mean = total / len(settled) if settled else None
    lower = estimate - 1.2816 * se
    return {
        "filled_in_sample": len(settled), "clusters": len(amounts),
        "losses": sum(not won for _, won, _, _ in settled), "total_usd": float(total),
        "mean_usd": float(mean) if mean is not None else None,
        "se": se if math.isfinite(se) else None,
        "lower90": lower if math.isfinite(lower) else None,
        "t": t if math.isfinite(t) else None,
    }, mean


def _diagnostics(lead, sample, settled, violations):
    missed = sum(r["status"] in ("missed", "below_min") for r in sample)
    filled = sum(r["status"] == "filled" for r in sample)
    info = {"missed_triggers": missed,
            "missed_fraction": missed / (filled + missed) if filled + missed else None}
    if lead == 3:
        wide = {r["market"] for r in sample if r["status"] == "not_by_book"}
        invalid = {v["id"] for v in violations}
        triggered = {r["market"] for r in sample if r["status"] in ("filled", "missed", "below_min")
                     and r["id"] not in invalid}
        info.update({"not_by_book": sum(r["status"] == "not_by_book" for r in sample),
                     "wide_without_trigger_markets": sorted(wide - triggered),
                     "wide_without_trigger_market_count": len(wide - triggered),
                     "violation_count": len(violations), "violations": violations})
    if lead in (2, 3):
        groups = defaultdict(lambda: defaultdict(list))
        for ticket in settled:
            row = ticket[0]
            if lead == 3:
                asset, et_day = row["cluster"].rsplit(" ", 1)
                groups["asset"][asset].append(ticket)
                groups["market_type"][row.get("market_type", "unknown")].append(ticket)
                day = date.fromisoformat(et_day)
            else:
                start = row.get("event_start_ms")
                day = datetime.fromtimestamp(_ms(start, "event_start_ms") / 1000, timezone.utc).date() if start is not None else None
                price = _number(row["avg_px"], "avg_px")
                if price < D(".50"):
                    bucket = "below 0.50"
                elif price < D(".70"):
                    bucket = "[0.50,0.70)"
                elif price < D(".85"):
                    bucket = "[0.70,0.85)"
                else:
                    bucket = "[0.85,0.95]"
                groups["entry_price"][bucket].append(ticket)
                bad_time = row.get("incorrect_start_time")
                groups["incorrect_start_time"][{True: "yes", False: "no", None: "unknown"}[bad_time]].append(ticket)
            weekday = "unknown" if day is None else ("weekend" if day.weekday() >= 5 else "weekday")
            groups["weekday"][weekday].append(ticket)
        info["breakdowns"] = {k: {label: _stats(items)[0] for label, items in by_label.items()}
                              for k, by_label in groups.items()}
    if lead == 1:
        missing_reason = any(r.get("reason") is None for r in sample if r["status"] in ("missed", "below_min"))
        ask_moved = sum(r.get("reason") == "ask_moved" for r in sample if r["status"] in ("missed", "below_min"))
        info["missed_ask_moved"] = {"identified": ask_moved, "reasons_complete": not missing_reason,
                                   "fraction_of_triggers": ask_moved / (filled + missed)
                                   if not missing_reason and (filled + missed) else None}
    return info


def _additional_observations(lead, rows, start, end, clock, outcomes):
    """Recorder diagnostics are optional and never enter a primary verdict.

    diagnostic_fill holds executed alternative-model tickets (same economics
    as a decision). Without those records the variant is explicitly unknown.
    """
    if lead == 3:
        return {}
    variants = ("0.5s", "2s") if lead == 1 else ("tape",)
    variant_rows = {name: [] for name in variants}
    trades = Counter()
    seconds = Counter()
    for r in rows:
        if r.get("lead", lead) != lead or r.get("stage", "paper") != "paper":
            continue
        kind = r.get("type")
        if kind == "diagnostic_fill" and r.get("variant") in variant_rows:
            if start <= _ms(r.get("t_d"), "diagnostic_fill.t_d") <= end:
                variant_rows[r["variant"]].append(r)
        if lead != 1 or kind not in ("binance_trade", "binance_second"):
            continue
        if not start <= _ms(r.get("ts_ms"), "Binance diagnostic ts_ms") <= end:
            continue
        if kind == "binance_trade":
            if not isinstance(r.get("late"), bool):
                raise ValueError("binance_trade.late must be a boolean")
            trades[r["late"]] += 1
        else:
            if r.get("closed_by") not in ("trade", "timer"):
                raise ValueError("binance_second.closed_by must be trade or timer")
            seconds[r["closed_by"]] += 1
    diagnostics = {}
    for variant, items in variant_rows.items():
        known = []
        seen = set()
        for row in items:
            market, token = _identifier(row, "market"), _identifier(row, "token")
            if market in seen:
                raise ValueError(f"duplicate diagnostic {variant} fill on {market}")
            seen.add(market)
            shares, cost = _fill(row, lead)
            result = outcomes.get(market)
            if result is None or result[2] > clock:
                continue
            if result[1] < row["t_d"]:
                raise ValueError("diagnostic fill after resolution")
            won = token == result[0]
            known.append((row, won, (shares if won else D(0)) - cost, result[2]))
        diagnostics[variant] = {"recorded_fills": len(items), "resolved_fills": len(known),
                                "stats": _stats(known)[0] if known else None}
    extra = {"alternative_models": diagnostics}
    if lead == 1:
        n_trades, n_seconds = sum(trades.values()), sum(seconds.values())
        extra.update({"binance_trades": n_trades, "late_binance_trades": trades[True],
                      "late_binance_trade_fraction": trades[True] / n_trades if n_trades else None,
                      "binance_seconds": n_seconds, "seconds_closed_by_timer": seconds["timer"],
                      "timer_second_fraction": seconds["timer"] / n_seconds if n_seconds else None})
    return extra


def evaluate(lead: int, rows: list[dict], as_of_ms: int, day0_ms: int, *, continued: bool = False) -> dict:
    """Evaluate a frozen cohort, or all paper through as_of for the live comparison.

    The 30/60-day frequency checks count executions in [day0, checkpoint).
    Calendar minima are elapsed complete UTC days. We include tied decisions at
    the sample cutoff. The ordered settled prefix stops at its first unknown
    outcome. The time a prefix becomes knowable is its latest outcome receipt.
    """
    if type(lead) is not int or lead not in VOLUME:
        raise ValueError("paper lead must be 1, 2 or 3")
    start, as_of = _ms(day0_ms, "day0_ms"), _ms(as_of_ms, "as_of_ms")
    if start % DAY_MS or as_of < start:
        raise ValueError("day0 must be UTC midnight at or before as_of")
    decisions, outcomes, resumes, statuses = _journal(lead, rows, start, as_of)
    checkpoints, stops = [], []
    first_window = {1: 30, 2: 60}.get(lead)
    liquidity_at = start + first_window * DAY_MS if first_window else None
    liquidity = None
    pause_at, resume_at, rare_at = None, None, None
    if liquidity_at is not None and liquidity_at <= as_of:
        count = sum(r["status"] == "filled" and _execution_ms(r, lead) < liquidity_at
                    for r in decisions if r["t_d"] < liquidity_at)
        minimum = 30 if lead == 1 else 150
        liquidity = {"name": f"first_{first_window}_days_fills", **_stamp(liquidity_at),
                     **_criterion(count, ">=", minimum)}
        if count < minimum:
            if lead == 1:
                rare_at = liquidity_at
            else:
                pause_at = liquidity_at
    if resumes:
        resume_at = resumes[0]
        if pause_at is None or resume_at < pause_at:
            raise ValueError("season_resume requires the one-shot 60-day frequency pause")
    min_fills, min_clusters, min_days = VOLUME[lead]
    calendar_at = start + min_days * DAY_MS
    candidates, fills, violations = [], [], []
    seen_markets, clusters = set(), set()
    cutoff = None
    during_pause = 0
    pending_execution = []
    for row in decisions:
        td = row["t_d"]
        if not continued and cutoff is not None and td > cutoff:
            break
        if rare_at is not None and td >= rare_at:
            break
        if pause_at is not None and td >= pause_at and (resume_at is None or td < resume_at):
            during_pause += 1
            continue
        if row["status"] in ("filled", "missed", "below_min") and _execution_ms(row, lead) > as_of:
            pending_execution.append(row)
            continue
        candidates.append(row)
        if row["status"] != "filled":
            continue
        market = row["market"]
        _identifier(row, "token")
        if market in seen_markets:
            raise ValueError(f"more than one paper fill on market {market}")
        seen_markets.add(market)
        if lead == 3:
            reasons = book_violations(row)
            if reasons:
                violations.append({"id": row["id"], "market": market, **_stamp(td), "reasons": reasons})
                continue
        shares, cost = _fill(row, lead)
        fills.append((row, shares, cost))
        clusters.add(row["cluster"])
        if cutoff is None and len(fills) >= min_fills and len(clusters) >= min_clusters:
            cutoff = max(td, calendar_at)

    # Count a checkpoint/loss at the earliest time its entire decision prefix
    # was knowable. A fast-settling later ticket cannot replace an earlier one.
    settled = []
    known_at, pnl, losses = start, D(0), 0
    failure_at, prefix_check = None, None
    evaluation_end = rare_at if rare_at is not None else as_of
    # A decision whose FAK has not happened yet cannot be backfilled with its
    # eventual status, nor can later tickets replace it in this prefix.
    first_pending_td = min((r["t_d"] for r in pending_execution), default=as_of + 1)
    for row, shares, cost in fills:
        if row["t_d"] >= first_pending_td:
            break
        outcome = outcomes.get(row["market"])
        if outcome is None:
            break
        winner, resolved, known = outcome
        if resolved < _execution_ms(row, lead):
            raise ValueError(f"paper execution after official resolution: {row['id']}")
        known_at = max(known_at, known)
        if known_at > evaluation_end:
            break
        if lead == 3 and winner not in row["books"]:
            raise ValueError(f"winning token missing from market's trigger books: {row['id']}")
        won = winner == row["token"]
        net = (shares if won else D(0)) - cost
        pnl += net
        losses += int(not won)
        settled.append((row, won, net, known_at))
        if lead in MAX_LOSSES and losses > MAX_LOSSES[lead]:
            failure_at = known_at
            stops.append({"name": "loss_limit", "decision_id": row["id"], "losses": losses,
                          **_stamp(failure_at)})
            break
        if lead == 2 and len(settled) == 210:
            prefix_check = {"name": "mean_first_210", "decision_id": row["id"], **_stamp(known_at),
                            **_criterion(pnl / 210, ">", 0)}
            if pnl <= 0:
                failure_at = known_at
                stops.append({"name": "nonpositive_first_210", **_stamp(failure_at)})
                break

    complete_cohort = cutoff is not None and cutoff <= as_of
    complete = (complete_cohort and len(settled) == len(fills)
                and not any(continued or r["t_d"] <= cutoff for r in pending_execution))
    verdict_at = None
    if failure_at is not None:
        verdict, verdict_at = "нет", failure_at
    elif rare_at is not None:
        verdict, verdict_at = "слишком редко", rare_at
        stops.append({"name": "too_few_first_30_days", **_stamp(rare_at)})
    elif pause_at is not None and resume_at is None:
        verdict, verdict_at = "пауза", pause_at
    elif complete:
        verdict_at = as_of if continued else max(cutoff, known_at)
        verdict = "да"  # Checked against every criterion below.
    else:
        verdict = "идёт"

    # Exclude later decisions/checkpoints from the report of a finished test.
    # During a seasonal pause outcomes of positions already open can still arrive.
    clock = as_of if verdict in ("идёт", "пауза") else verdict_at
    decision_end = min(clock, cutoff) if complete_cohort and not continued else clock
    sample = []
    for row in candidates:
        if row["t_d"] <= decision_end:
            if row["status"] in ("filled", "missed", "below_min") and _execution_ms(row, lead) > clock:
                pending_execution.append(row)
            else:
                sample.append(row)
    sample_ids = {r["id"] for r in sample}
    in_window = [r for r, _, _ in fills if r["id"] in sample_ids]
    violations = [v for v in violations if v["id"] in sample_ids]
    if liquidity is not None and liquidity_at <= clock:
        checkpoints.append(liquidity)
    if prefix_check is not None:
        checkpoints.append(prefix_check)
    if pause_at is not None and pause_at <= clock:
        checkpoints.append({"name": "seasonal_pause", **_stamp(pause_at), "result": "пауза"})
    if resume_at is not None and resume_at <= clock:
        checkpoints.append({"name": "seasonal_continuation", **_stamp(resume_at), "result": "resumed"})
    checkpoints.sort(key=lambda item: item["at_ms"])
    stats, exact_mean = _stats(settled)
    days = (decision_end - start) // DAY_MS
    criteria = {"fills": _criterion(stats["filled_in_sample"], ">=", min_fills),
                "clusters": _criterion(stats["clusters"], ">=", min_clusters),
                "complete_utc_days": _criterion(days, ">=", min_days),
                "mean_usd": _criterion(exact_mean, ">=", MIN_MEAN[lead])}
    if lead in MAX_LOSSES:
        criteria["losses"] = _criterion(stats["losses"], "<=", MAX_LOSSES[lead])
    if lead == 2:
        criteria["lower90"] = _criterion(stats["lower90"], ">", 0)
    if lead == 3:
        criteria["rule_violations"] = _criterion(len(violations), "==", 0)
    if verdict == "да" and any(item["result"] == "FAIL" for item in criteria.values()):
        verdict = "нет"

    counts = Counter(r["status"] for r in sample)
    unresolved = [r["id"] for r in in_window if r["market"] not in outcomes or outcomes[r["market"]][2] > clock]
    frozen_at = cutoff if complete_cohort and cutoff <= clock and not continued else None
    last_known = settled[-1][3] if settled else None
    diagnostics = _diagnostics(lead, sample, settled, violations)
    diagnostics.update(_additional_observations(lead, rows, start, decision_end, clock, outcomes))
    return {
        "lead": lead, "stage": "paper", "continued": continued, "verdict": verdict,
        "verdict_at_ms": verdict_at, "verdict_at_utc": _utc(verdict_at),
        "as_of_ms": as_of, "as_of_utc": _utc(as_of), "day0_ms": start, "day0_utc": _utc(start),
        "sample_cutoff_ms": frozen_at, "sample_cutoff_utc": _utc(frozen_at),
        "status_counts": {status: counts[status] for status in statuses},
        "sample_fills": len(in_window), "sample_clusters": len({r["cluster"] for r in in_window}),
        "calendar_days": days, "unresolved_ids": unresolved,
        "last_included_outcome_known_at_ms": last_known, "last_included_outcome_known_at_utc": _utc(last_known),
        "pending_execution_ids": [r["id"] for r in pending_execution if r["t_d"] <= decision_end],
        "settled_prefix_count": len(settled), "stats": stats, "criteria": criteria,
        "checkpoints": checkpoints, "stops": stops, "ignored_during_seasonal_pause": during_pause,
        "diagnostics": diagnostics,
    }
