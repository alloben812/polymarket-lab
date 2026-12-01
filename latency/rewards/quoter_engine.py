"""Deterministic paper account for the registered P/O half-band quoter (no network or SDK)."""

from __future__ import annotations

from datetime import UTC, datetime
from math import isfinite

MINUTE = 60_000
HORIZONS = (5, 30, 120)
EPS = 1e-9


def initial_state(budget=200):
    if not isfinite(budget) or budget <= 0:
        raise ValueError("invalid paper budget")
    return dict(
        version=1,
        budget=float(budget),
        last_ms=None,
        last_refresh=None,
        seen_trades=[],
        mids={},
        settlements={},
        accounts={
            model: dict(
                markets={},
                daily={},
                fills=0,
                pairs_merged_shares=0.0,
                pair_pnl_usd=0.0,
                settlement_pnl_usd=0.0,
                unknown_settlements=0,
                pending=[],
                markouts={
                    str(h): dict(known=0, missing=0, shares=0.0, pnl_usd=0.0)
                    for h in HORIZONS
                },
            )
            for model in ("P", "O")
        },
    )


def market():
    return dict(
        qty=[0.0, 0.0],
        cost=[0.0, 0.0],
        order=None,
        uncertain=False,
        uncertain_reserve=0.0,
    )


def locked(m):
    cost = sum(m["cost"])
    order = m["order"]
    if m["uncertain"]:
        return max(m["uncertain_reserve"], cost)
    if not order or not any(order["live"]):
        return cost
    open_cost = sum(
        order["size"] * p for p, on in zip(order["prices"], order["live"]) if on
    )
    return max(order["size"], cost + open_cost)


def capital_limit(state, acc):
    realized = acc["pair_pnl_usd"] + acc["settlement_pnl_usd"]
    return max(0.0, state["budget"] + min(0.0, realized))


def watched(state):
    return {
        cid
        for acc in state["accounts"].values()
        for cid, m in acc["markets"].items()
        if m["order"] is not None or sum(m["qty"]) > EPS or m["uncertain"]
    } | {p["cid"] for acc in state["accounts"].values() for p in acc["pending"]}


def daily_bucket(acc, ts, cid):
    day = datetime.fromtimestamp(ts / 1000, UTC).date().isoformat()
    return (
        acc["daily"]
        .setdefault(day, {})
        .setdefault(cid, dict(raw=0.0, known=0, missing=0))
    )


def log(kind, model, cid, ts, **fields):
    return dict(kind=kind, model=model, cid=cid, ts_ms=ts, **fields)


def sample_order(model, acc, cid, m, ts, e=None):
    o = m["order"]
    if o is None or o["sampled"] or ts != o["placed"] + 30_000:
        return []
    o["sampled"] = True
    fields = dict(
        competitor=None,
        own=None,
        share=None,
        reward_usd=None,
        rate=o["rate"],
        status="unknown",
    )
    at = ts if e is None else e.get("book_ms", ts - (e.get("observed_age_ms") or 0))
    fields["book_ms"] = None if e is None else at
    fields["book_age_ms"] = ts - at if e is not None and at is not None else None
    fields["temporal_basis"] = (
        "missing"
        if e is None or at is None
        else "at_sample"
        if at == ts
        else "last_observed_book"
    )
    fields["t_sample"] = ts
    valid = (
        e is not None
        and e.get("valid", True)
        and at is not None
        and o["placed"] <= at <= ts
    )
    report_band = e is not None and e.get("report_band_sides", False)
    if report_band:
        for side, field in enumerate(("yes_in_band", "no_in_band")):
            fields[field] = (
                False if not m["uncertain"] and not o["live"][side] else None
            )
    if valid and not m["uncertain"]:
        from latency.rewards.quoter_selection import score_resting

        book = e.get("yes_book")
        if book is not None:
            try:
                value = score_resting(
                    book,
                    e.get("minimum", o["size"]),
                    e.get("band_cents", o["band_cents"]),
                    *o["prices"],
                    *o["live"],
                    quoted_size=o["size"],
                )
                if report_band:
                    for side, field, inside in (
                        (0, "yes_in_band", "yes_inside"),
                        (1, "no_in_band", "no_inside"),
                    ):
                        if o["live"][side] and isinstance(value.get(inside), bool):
                            fields[field] = value[inside]
                own, comp, share = (
                    value.get(x) for x in ("own", "competitor", "share")
                )
                if (
                    all(
                        x is not None and isfinite(x) and x >= 0
                        for x in (own, comp, share)
                    )
                    and share <= 1
                ):
                    fields.update(
                        own=own,
                        competitor=comp,
                        share=share,
                        reward_usd=o["rate"] * share / 1440,
                        status="known",
                    )
            except (KeyError, TypeError, ValueError):
                pass
    if not m["uncertain"] and not any(o["live"]):
        fields.update(own=0.0, share=0.0, reward_usd=0.0, status="no_live_order")
    bucket = daily_bucket(acc, ts, cid)
    if fields["reward_usd"] is None:
        bucket["missing"] += 1
    else:
        bucket["known"] += 1
        bucket["raw"] += fields["reward_usd"]
    return [log("sample", model, cid, ts, **fields)]


def place_candidate(state, acc, row, t, held):
    """Apply the registered tests in order and reserve the accepted quote."""
    cid = row["cid"]
    if not row.get("selected", True):
        return "not_selected", 0
    if cid in state["settlements"]:
        return "already_settled", 0
    m = acc["markets"].setdefault(cid, market())
    if m["uncertain"]:
        return "uncertain_previous_inventory", 0
    if not row.get("eligible", True):
        return "ineligible", 0
    prices = [row.get("yes_bid"), row.get("no_bid")]
    size, rate, band = row.get("size"), row.get("rate"), row.get("band_cents")
    if not all(
        isinstance(x, (int, float)) and isfinite(x) for x in [*prices, size, rate, band]
    ) or (
        not all(0 < p < 1 for p in prices)
        or sum(prices) >= 1 + EPS
        or size <= 0
        or rate < 0
        or band <= 0
        or row.get("book_ms", t) > t
    ):
        return "invalid_quote_inputs", 0
    qty = m["qty"]
    live = [qty[0] <= qty[1] + EPS, qty[1] <= qty[0] + EPS]
    if sum(live) == 1:
        side = 0 if live[0] else 1
        if not row.get(("yes_only_inside", "no_only_inside")[side], False):
            return "remaining_side_outside_band", 0
    before = locked(m)
    m["order"] = dict(
        prices=prices,
        live=live,
        size=size,
        placed=t,
        rate=rate,
        band_cents=band,
        sampled=False,
    )
    need = locked(m) - before
    if held + need > capital_limit(state, acc) + EPS:
        m["order"] = None
        return "insufficient_free_capital", 0
    return "quoted", need


def refresh(state, e, *, admissions=None):
    t = e["ts_ms"]
    if state["last_refresh"] == t:
        return []
    candidates = e["markets"]
    if len({r["cid"] for r in candidates}) != len(candidates):
        raise ValueError("duplicate market")
    records = []
    for model, acc in state["accounts"].items():
        for cid, m in acc["markets"].items():
            o = m["order"]
            if o:
                if t < o["placed"] + MINUTE:
                    raise ValueError("minute refresh arrived early")
                if not o["sampled"]:
                    records += sample_order(model, acc, cid, m, o["placed"] + 30_000)
                m["order"] = None
        held = sum(locked(m) for m in acc["markets"].values())
        # Give existing unpaired inventory priority within this hour's eligible roster.
        rows = sorted(
            candidates,
            key=lambda row: (
                0 if sum(acc["markets"].get(row["cid"], {}).get("qty", [])) > EPS else 1
            ),
        )
        for r in rows:
            cid = r["cid"]
            result, need = place_candidate(state, acc, r, t, held)
            if admissions is not None:
                admissions[model][cid] = result
            if result == "quoted":
                m = acc["markets"][cid]
                order = m["order"]
                held += need
                records.append(
                    log(
                        "quote",
                        model,
                        cid,
                        t,
                        prices=order["prices"],
                        live=order["live"].copy(),
                        size=order["size"],
                        reserved_usd=locked(m),
                    )
                )
    state["last_refresh"] = t
    return records


def fill(acc, m, model, cid, side, e):
    o = m["order"]
    t = e["ts_ms"]
    size = o["size"]
    price = o["prices"][side]
    o["live"][side] = False
    m["qty"][side] += size
    m["cost"][side] += size * price
    both = min(m["qty"])
    gain = 0.0
    if both > EPS:
        basis = []
        for k in range(2):
            q = m["qty"][k]
            b = m["cost"][k] * both / q
            basis.append(b)
            m["qty"][k] = max(0.0, q - both)
            m["cost"][k] = max(0.0, m["cost"][k] - b) if m["qty"][k] > EPS else 0.0
        gain = both - sum(basis)
        acc["pairs_merged_shares"] += both
        acc["pair_pnl_usd"] += gain
    acc["fills"] += 1
    fid = acc["fills"]
    for h in HORIZONS:
        target = ((t + h * MINUTE + MINUTE - 1) // MINUTE) * MINUTE
        acc["pending"].append(
            dict(
                cid=cid,
                fill_id=fid,
                due_ms=target,
                minutes=h,
                side=side,
                price=price,
                size=size,
            )
        )
    return log(
        "fill",
        model,
        cid,
        t,
        fill_id=fid,
        outcome=side,
        size=size,
        price=price,
        print_size=e["size"],
        print_smaller_than_quote=e["size"] < size,
        observed_print_price=e["price"],
        merged_shares=both,
        pair_pnl_usd=gain,
        trade_id=e["trade_id"],
        placed_ms=o["placed"],
        maker_fee_usd=0.0,
    )


def trade(state, e):
    cid, t = e["cid"], e["ts_ms"]
    if (
        e["outcome"] not in (0, 1)
        or e["side"] not in ("BUY", "SELL")
        or not 0 <= e["price"] <= 1
        or not isfinite(e["size"])
        or e["size"] <= 0
    ):
        raise ValueError("invalid trade")
    if not e["trade_id"]:
        raise ValueError("trade identity required")
    ident = [cid, str(e["trade_id"])]
    fills_seen = state.get("filled_print_ids", {}).get(cid, {})
    if ident in state["seen_trades"] or str(e["trade_id"]) in fills_seen:
        return []
    state["seen_trades"].append(ident)
    # An aggressive sell hits this token's bid. A buy hits the opposite token's bid on the mirror.
    side = e["outcome"] if e["side"] == "SELL" else 1 - e["outcome"]
    px = e["price"] if e["side"] == "SELL" else 1 - e["price"]
    venue = e.get("venue_ms", t)
    records = []
    for model, acc in state["accounts"].items():
        m = acc["markets"].get(cid)
        o = m["order"] if m else None
        if not o or m["uncertain"] or not o["live"][side]:
            continue
        if not (o["placed"] < venue <= t <= o["placed"] + MINUTE):
            continue
        # Both prices are observed on a decimal tick grid. Round away the binary representation error of 1-p.
        limit = round(o["prices"][side], 9)
        observed = round(px, 9)
        if observed < limit or model == "O" and observed == limit:
            records.append(fill(acc, m, model, cid, side, e))
    if records:
        state.setdefault("filled_print_ids", {}).setdefault(cid, {})[
            str(e["trade_id"])
        ] = True
    return records


def gap(state, e):
    t = e["ts_ms"]
    start = e.get("start_ms", t)
    if start > t:
        raise ValueError("invalid gap bounds")
    out = []
    for model, acc in state["accounts"].items():
        for cid, m in acc["markets"].items():
            if e.get("cid") not in (None, cid) or m["uncertain"]:
                continue
            o = m["order"]
            if (
                not o
                or not any(o["live"])
                or start > o["placed"] + MINUTE
                or t <= o["placed"]
            ):
                continue
            m["uncertain_reserve"] = locked(m)
            m["uncertain"] = True
            out.append(
                log(
                    "gap",
                    model,
                    cid,
                    t,
                    start_ms=start,
                    status="inventory_unknown",
                    reason=e.get("reason", "missing_print_coverage"),
                )
            )
    return out


def mark(state, e):
    cid, t = e["cid"], e["ts_ms"]
    if t % MINUTE:
        raise ValueError("mark requires a minute boundary")
    val = e.get("mid") if e.get("valid", True) else None
    observed = e.get("book_ms", t - (e.get("observed_age_ms") or 0))
    if val is not None and (
        not isfinite(val) or not 0 <= val <= 1 or observed is None or observed > t
    ):
        raise ValueError("invalid mark")
    history = state["mids"].setdefault(cid, [])
    if val is not None and (not history or [observed, val] != history[-1][:2]):
        history.append([observed, val, t])
    records = []
    for model, acc in state["accounts"].items():
        keep = []
        for p in acc["pending"]:
            due = p["due_ms"]
            if p["cid"] != cid or due > t:
                keep.append(p)
                continue
            last = max(
                (
                    x
                    for x in history
                    if due - 10 * MINUTE <= x[0] <= due
                    and (x[2] if len(x) > 2 else x[0]) <= due
                ),
                key=lambda x: x[0],
                default=None,
            )
            outcome = state["settlements"].get(cid)
            if outcome and outcome["ts_ms"] <= due:
                mid = outcome["payout"]
                source = "settlement"
                at = outcome["ts_ms"]
            elif last:
                at, mid = last[:2]
                source = "boundary" if at == due else "previous_10_minutes"
            else:
                at = mid = None
                source = "missing"
            stats = acc["markouts"][str(p["minutes"])]
            per = (
                None
                if mid is None
                else (mid if p["side"] == 0 else 1 - mid) - p["price"]
            )
            if per is None:
                stats["missing"] += 1
            else:
                stats["known"] += 1
                stats["shares"] += p["size"]
                stats["pnl_usd"] += p["size"] * per
            records.append(
                log(
                    "markout",
                    model,
                    cid,
                    t,
                    fill_id=p["fill_id"],
                    horizon_min=p["minutes"],
                    due_ms=due,
                    source=source,
                    mark_observed_ms=at,
                    mid=mid,
                    per_share=per,
                    size=p["size"],
                    pnl_usd=None if per is None else p["size"] * per,
                )
            )
        acc["pending"] = keep
    state["mids"][cid] = [x for x in history if t - 10 * MINUTE <= x[0] <= t]
    return records


def settle(state, e):
    cid, t, p = e["cid"], e["ts_ms"], e["yes_payout"]
    if p not in (0, 1):
        raise ValueError("invalid settlement")
    old = state["settlements"].get(cid)
    if old:
        if old["payout"] != p:
            raise ValueError("conflicting settlement")
        return []
    state["settlements"][cid] = {"ts_ms": t, "payout": p}
    out = []
    for model, acc in state["accounts"].items():
        m = acc["markets"].get(cid)
        if not m:
            continue
        if m["uncertain"]:
            acc["unknown_settlements"] += 1
            net = None
        else:
            net = m["qty"][0] * p + m["qty"][1] * (1 - p) - sum(m["cost"])
            acc["settlement_pnl_usd"] += net
        if (
            m["order"]
            and not m["order"]["sampled"]
            and t >= m["order"]["placed"] + 30_000
        ):
            out += sample_order(model, acc, cid, m, m["order"]["placed"] + 30_000)
        acc["markets"].pop(cid)
        out.append(log("settlement", model, cid, t, yes_payout=p, pnl_usd=net))
    return out


def step(state, event, *, admissions=None):
    t = event["ts_ms"]
    if (
        type(t) is not int
        or t < 0
        or state["last_ms"] is not None
        and t < state["last_ms"]
    ):
        raise ValueError("event times must be chronological UTC milliseconds")
    if t != state["last_ms"]:
        state["seen_trades"] = []
    kind = event["kind"]
    if kind == "sample":
        out = []
        for model, acc in state["accounts"].items():
            cid = event["cid"]
            m = acc["markets"].get(cid)
            if m:
                out += sample_order(model, acc, cid, m, t, event)
    elif kind == "refresh":
        out = refresh(state, event, admissions=admissions)
    else:
        handler = {
            "trade": trade,
            "gap": gap,
            "mark": mark,
            "settle": settle,
        }[kind]
        out = handler(state, event)
    state["last_ms"] = t
    return out


def summary(state, as_of_ms=None):
    t = as_of_ms if as_of_ms is not None else state["last_ms"]
    if t is None:
        t = 0
    if state["last_ms"] is not None and t < state["last_ms"]:
        raise ValueError("summary would look ahead")
    today = datetime.fromtimestamp(t / 1000, UTC).date().isoformat()
    out = {}
    for model, acc in state["accounts"].items():
        ms = acc["markets"]
        held = sum(locked(m) for m in ms.values())
        raw = floor = 0.0
        known = miss = 0
        closed_credit = 0.0
        open_day = False
        daily = {}
        for day, buckets in acc["daily"].items():
            day_rows = {}
            end_ms = (
                int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
                + 1440 * MINUTE
            )
            finished = day < today and (state["last_ms"] or 0) >= end_ms - 30_000
            for cid, b in buckets.items():
                paid = b["raw"] if b["raw"] >= 1 else 0.0
                day_rows[cid] = {
                    **b,
                    "provisional_floor_usd": paid,
                    "final_usd": paid if finished and b["missing"] == 0 else None,
                }
                raw += b["raw"]
                floor += paid
                known += b["known"]
                miss += b["missing"]
                if not finished or b["missing"]:
                    open_day = True
                else:
                    closed_credit += paid
            daily[day] = day_rows
        pnl = 0.0
        uncertain = []
        positions = []
        for cid, m in ms.items():
            if not m["uncertain"] and not any(m["qty"]):
                continue
            recent = max(
                (x for x in state["mids"].get(cid, []) if t - 10 * MINUTE <= x[0] <= t),
                default=None,
                key=lambda x: x[0],
            )
            basis = sum(m["cost"])
            value = None
            if m["uncertain"]:
                uncertain.append(cid)
            elif recent:
                value = m["qty"][0] * recent[1] + m["qty"][1] * (1 - recent[1]) - basis
            if value is None:
                pnl = None
            elif pnl is not None:
                pnl += value
            positions.append(
                dict(
                    cid=cid,
                    yes_shares=m["qty"][0],
                    no_shares=m["qty"][1],
                    cost_usd=basis,
                    uncertain=m["uncertain"],
                    mark_yes=recent[1] if recent else None,
                    mark_ms=recent[0] if recent else None,
                    open_pnl_usd=value,
                )
            )
        out[model] = dict(
            fills=acc["fills"],
            pairs_merged_shares=acc["pairs_merged_shares"],
            pair_pnl_usd=acc["pair_pnl_usd"],
            settlement_pnl_usd=acc["settlement_pnl_usd"],
            unknown_settlements=acc["unknown_settlements"],
            locked_usd=held,
            free_usd=capital_limit(state, acc) - held,
            paper_capital_limit_usd=capital_limit(state, acc),
            inventory_cost_usd=sum(sum(m["cost"]) for m in ms.values()),
            inventory_mark_pnl_usd=None if uncertain else pnl,
            reward_raw_usd=raw,
            reward_credited_lower_bound_usd=floor,
            reward_final_usd=None if open_day else closed_credit,
            known_samples=known,
            missing_samples=miss,
            uncertain_markets=uncertain,
            open_inventory=positions,
            markouts={
                h: dict(
                    s,
                    mean_per_share=s["pnl_usd"] / s["shares"] if s["shares"] else None,
                )
                for h, s in acc["markouts"].items()
            },
            pending_markouts=len(acc["pending"]),
            daily=daily,
        )
    return out
