"""As-of reports for the live paper account. All amounts are hypothetical USD."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
import time

from .quoter_engine import HORIZONS, MINUTE, initial_state, summary
from .quoter_fill_report import (
    band_stats,
    fill_assessments,
    first_resolution,
    prior_fills,
    valuation_totals,
)
from .quoter_store import period_coverage, unpack


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="seconds")


def day(tick):
    return stamp(tick * MINUTE)[:10]


def threshold(x):
    return x if x >= 1 else 0.0


def observed_sum(x, y):
    return None if x is None or y is None else x + y


def model_counts():
    return dict(
        counts=Counter(),
        markets=defaultdict(Counter),
        fills={},
        prior_fills={},
        markouts={},
        quote_samples={},
        rewards=defaultdict(Counter),
    )


def record(m, r):
    counts = m["counts"]
    kind, cid = r["kind"], r["cid"]
    market = m["markets"][cid]
    counts[kind] += 1
    market[kind] += 1
    if kind == "quote":
        m["quote_samples"][(cid, r["ts_ms"] + 30000)] = None
    elif kind == "fill":
        m["fills"][r["fill_id"]] = r
        for key in ("merged_shares", "pair_pnl_usd", "maker_fee_usd"):
            counts[key] += r[key]
        counts["smaller_prints"] += bool(r["print_smaller_than_quote"])
        counts["pair_losses_usd"] += min(0, r["pair_pnl_usd"])
    elif kind == "settlement":
        if r["pnl_usd"] is None:
            counts["missing_settlements"] += 1
        else:
            counts["settlement_pnl_usd"] += r["pnl_usd"]
            counts["settlement_losses_usd"] += min(0, r["pnl_usd"])
    elif kind == "markout":
        m["markouts"][(r["fill_id"], r["horizon_min"])] = r
    elif kind == "sample":
        if "yes_in_band" not in r and "no_in_band" not in r:
            counts["samples_without_side_fields"] += 1
        key = cid, r["ts_ms"]
        if key in m["quote_samples"]:
            m["quote_samples"][key] = (
                (False, False, False)
                if r.get("status") == "no_live_order"
                else (
                    r.get("yes_in_band"),
                    r.get("no_in_band"),
                    (r.get("own") or 0) > 0,
                )
            )
        bucket = m["rewards"][(day(r["ts_ms"] // MINUTE), cid)]
        if r["reward_usd"] is None:
            bucket["missing"] += 1
            counts["unknown_samples"] += 1
            return
        bucket["raw"] += r["reward_usd"]
        bucket["known"] += 1
        counts["known_samples"] += 1
        if r.get("status") == "no_live_order":
            counts["no_live_order"] += 1
        elif r.get("book_ms") is not None:
            age = r["ts_ms"] - r["book_ms"]
            counts["exact_books" if age == 0 else "previous_books"] += 1
            counts["book_age_sum_ms"] += age
            counts["book_age_max_ms"] = max(counts["book_age_max_ms"], age)
        for key in ("competitor", "share"):
            if r.get(key) is not None:
                market[key] += r[key]
                market[key + "_n"] += 1


def horizon_stats(m, end):
    rows = {}
    for h in HORIZONS:
        s = Counter()
        for fid, fill in m["fills"].items():
            fill_ms = fill["ts_ms"]
            r = m["markouts"].get((fid, h))
            if not r:
                due = (fill_ms + (h + 1) * MINUTE - 1) // MINUTE * MINUTE
                s["pending" if due >= end * MINUTE else "missing"] += 1
            elif r.get("pnl_usd") is None:
                s["missing"] += 1
            else:
                s["known"] += 1
                s["shares"] += r["size"]
                s["pnl_usd"] += r["pnl_usd"]
                s["losses_usd"] += min(0, r["pnl_usd"])
                s[r["source"]] += 1
                if r.get("mark_observed_ms") is not None:
                    s["max_age_ms"] = max(
                        s["max_age_ms"], r["due_ms"] - r["mark_observed_ms"]
                    )
        rows[str(h)] = {
            k: s[k]
            for k in (
                "known",
                "missing",
                "pending",
                "shares",
                "boundary",
                "previous_10_minutes",
                "settlement",
            )
        }
        rows[str(h)].update(
            max_age_ms=s["max_age_ms"] if s["known"] else None,
            pnl_usd=s["pnl_usd"] if s["known"] else None,
            losses_usd=s["losses_usd"] if s["known"] else None,
            mean_per_share=s["pnl_usd"] / s["shares"] if s["shares"] else None,
        )
    return rows


def prior_missing_reward_caps(db, campaign_start, start):
    """A missed sample can earn at most its whole pool rate divided by 1440."""
    caps = {model: defaultdict(list) for model in ("P", "O")}
    for (raw,) in db.execute(
        "SELECT records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
        (max(start - start % 1440, campaign_start), start),
    ):
        for sample in unpack(raw):
            if sample["kind"] == "sample" and sample["reward_usd"] is None:
                rate = sample.get("rate")
                caps[sample["model"]][sample["cid"]].append(
                    rate / 1440 if rate is not None else float("inf")
                )
    return caps


def model_report(
    m, opening, closing, ticks, start, end, campaign_start, resolutions, prior_caps
):
    counts = m["counts"]
    daily = {}
    open_daily = (opening or {}).get("daily", {})
    for utc_day in range(start // 1440, (end - 1) // 1440 + 1):
        first, last = max(start, utc_day * 1440), min(end, (utc_day + 1) * 1440)
        observed = sum(t in ticks for t in range(first, last))
        daily[day(first)] = dict(
            expected_minutes=last - first,
            accounted_minutes=observed,
            gross_known_usd=0.0,
            threshold_delta_usd=0.0,
            missing_samples=0,
            known_samples=0,
            full_day_in_report=last - first == 1440,
            full_day_since_launch=campaign_start <= utc_day * 1440,
            utc_day_closed=end >= (utc_day + 1) * 1440,
        )
    for (d, cid), b in m["rewards"].items():
        row = daily[d]
        row["gross_known_usd"] += b["raw"]
        row["missing_samples"] += b["missing"]
        row["known_samples"] += b["known"]
        baseline = open_daily.get(d, {}).get(cid, {})
        prior = baseline.get("raw", 0.0)
        # Match the engine's unrounded market/day bucket exactly at the dollar threshold.
        after = (
            (closing or {})
            .get("daily", {})
            .get(d, {})
            .get(cid, {})
            .get("raw", prior + b["raw"])
        )
        if opening is None and d == day(start) and start % 1440:
            row["threshold_delta_usd"] = None
        elif row["threshold_delta_usd"] is not None:
            row["threshold_delta_usd"] += threshold(after) - threshold(prior)
        missing_before = baseline.get("missing", 0)
        if missing_before and prior < 1 and b["raw"] > 0:
            caps = prior_caps.get(cid, [])
            ceiling = sum(caps) if len(caps) == missing_before else float("inf")
            if ceiling > 0 and after + ceiling >= 1:
                row.setdefault("prior_missing_reward_samples", {})[cid] = missing_before
        m["markets"][cid]["gross_known_usd"] += b["raw"]
    for row in daily.values():
        if not row["accounted_minutes"] or (
            row["missing_samples"] and not row["known_samples"]
        ):
            row["gross_known_usd"] = row["threshold_delta_usd"] = None
    values = [
        r["gross_known_usd"] for r in daily.values() if r["gross_known_usd"] is not None
    ]
    gross = sum(values) if values else None
    # The threshold delta needs a baseline for each included market/day.
    credit = 0.0
    for row in daily.values():
        credit = observed_sum(credit, row["threshold_delta_usd"])

    initial_mtm = (opening or {}).get("inventory_mark_pnl_usd")
    final_mtm = (closing or {}).get("inventory_mark_pnl_usd")
    inventory_change = (
        None if initial_mtm is None or final_mtm is None else final_mtm - initial_mtm
    )
    all_minutes = len(ticks) == end - start
    trading = None
    if (
        all_minutes
        and not counts["missing_settlements"]
        and inventory_change is not None
    ):
        trading = (
            counts["pair_pnl_usd"]
            + counts["settlement_pnl_usd"]
            + inventory_change
            - counts["maker_fee_usd"]
        )
    uncertain_rewards = counts["unknown_samples"] or any(
        "prior_missing_reward_samples" in row for row in daily.values()
    )
    net = None if uncertain_rewards else observed_sum(trading, credit)
    market_rows = [
        {
            "cid": cid,
            "quotes": v["quote"],
            "fills": v["fill"],
            "samples": v["sample"],
            "gross_known_usd": v["gross_known_usd"] if v["share_n"] else None,
            "mean_competitor": v["competitor"] / v["competitor_n"]
            if v["competitor_n"]
            else None,
            "mean_share": v["share"] / v["share_n"] if v["share_n"] else None,
        }
        for cid, v in sorted(m["markets"].items())
        if v["quote"] or v["sample"] or v["fill"]
    ]
    nbooks = counts["exact_books"] + counts["previous_books"]
    valuations = fill_assessments(m, resolutions, end)
    return dict(
        quotes=counts["quote"],
        fills=counts["fill"],
        smaller_prints=counts["smaller_prints"],
        merged_shares=counts["merged_shares"] if ticks else None,
        pair_pnl_usd=counts["pair_pnl_usd"] if ticks else None,
        pair_losses_usd=counts["pair_losses_usd"] if ticks else None,
        maker_fee_usd=counts["maker_fee_usd"] if ticks else None,
        settlement_pnl_known_usd=counts["settlement_pnl_usd"] if ticks else None,
        settlement_losses_usd=counts["settlement_losses_usd"] if ticks else None,
        missing_settlements=counts["missing_settlements"],
        opening_mark_pnl_usd=initial_mtm,
        closing_mark_pnl_usd=final_mtm,
        inventory_change_usd=inventory_change,
        trading_pnl_usd=trading,
        gross_known_usd=gross,
        threshold_delta_usd=credit,
        net_model_usd=net,
        end_inventory_cost_usd=(closing or {}).get("inventory_cost_usd"),
        open_inventory=(closing or {}).get("open_inventory"),
        uncertain_markets=(closing or {}).get("uncertain_markets"),
        free_usd=(closing or {}).get("free_usd"),
        locked_usd=(closing or {}).get("locked_usd"),
        known_samples=counts["known_samples"],
        missing_samples=counts["unknown_samples"],
        samples_without_side_fields=counts["samples_without_side_fields"],
        no_live_order=counts["no_live_order"],
        exact_books=counts["exact_books"],
        previous_books=counts["previous_books"],
        book_age_max_ms=counts["book_age_max_ms"] if nbooks else None,
        book_age_mean_ms=counts["book_age_sum_ms"] / nbooks if nbooks else None,
        markouts=horizon_stats(m, end),
        band_at_sample=band_stats(m["quote_samples"]),
        fill_valuations=valuations,
        fill_valuation_totals={
            group: {
                basis: valuation_totals(rows, basis)
                for basis in ("at_120m", "at_resolution")
            }
            for group, rows in valuations.items()
        },
        utc_days=daily,
        markets=market_rows,
    )


VARIANTS = {
    "A": "А · основной",
    "B": "Б · без рынков температуры",
    "V": "В · середина YES ≤ 0,10 или ≥ 0,90 на часовом отборе",
}


def build_report(db, start, end, *, campaign_start, variant="A", universe=None):
    """Summarize the half-open UTC minute interval, as known at its end."""
    if (
        not 0 <= campaign_start <= start < end
        or end * MINUTE > time.time_ns() // 1_000_000
    ):
        raise ValueError("invalid or unfinished reporting interval")
    if variant not in VARIANTS:
        raise ValueError("unknown paper variant")
    if start == campaign_start:
        opening = summary(initial_state(200), start * MINUTE)
    else:
        prev = db.execute(
            "SELECT audit FROM accounted WHERE minute=?", (start - 1,)
        ).fetchone()
        opening = unpack(prev[0])["summary"] if prev else {}
    decision_counts = dict(
        db.execute(
            "SELECT reason,count(*) FROM decisions WHERE minute>=? AND minute<? GROUP BY reason",
            (start, end),
        )
    )
    closing = {}
    ticks = set()
    resolutions = {}
    audit_counts = Counter()
    models = {k: model_counts() for k in ("P", "O")}
    for tick, records, audit in db.execute(
        "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
        (start, end),
    ):
        a = unpack(audit)
        ticks.add(tick)
        audit_counts["public_print_minutes"] += bool(a["public_prints_available"])
        audit_counts["boundary_prints_ignored"] += a["boundary_prints_ignored"]
        audit_counts["unmatched_market_minutes"] += len(a.get("unmatched_markets", ()))
        if tick == end - 1:
            closing = a["summary"]
        for event in a.get("inputs", ()):
            if (
                event["kind"] == "settle"
                and start * MINUTE <= event["ts_ms"] < end * MINUTE
            ):
                first_resolution(resolutions, event)
        for r in unpack(records):
            if start * MINUTE <= r["ts_ms"] < end * MINUTE:
                record(models[r["model"]], r)
    prior_fills(db, start, campaign_start, models, resolutions)
    prior_caps = prior_missing_reward_caps(db, campaign_start, start)
    return dict(
        variant=variant,
        resolution_tracking="open_inventory_or_pending_marks"
        if variant == "A"
        else "all_filled_markets",
        start_utc=stamp(start * MINUTE),
        end_exclusive_utc=stamp(end * MINUTE),
        minutes_expected=end - start,
        accounted_minutes=len(ticks),
        last_accounted_utc=stamp((max(ticks) + 1) * MINUTE) if ticks else None,
        decisions=decision_counts,
        coverage=dict(audit_counts),
        universe=period_coverage(db, start, end) if universe is None else universe,
        payout_observed=False,
        observed_payout_usd=None,
        models={
            k: model_report(
                v,
                opening.get(k),
                closing.get(k),
                ticks,
                start,
                end,
                campaign_start,
                resolutions,
                prior_caps[k],
            )
            for k, v in models.items()
        },
    )


def fmt(value, digits=2):
    return "н/д" if value is None else f"{value:.{digits}f}"


DECISION_STATES = {
    "missing_decision": "нет записи решения",
    "missed_cutoff": "пропущен срок постановки",
    "unconfirmed_before_boundary": "запись до границы не подтверждена",
    "missing_recent_book": "нет свежего снимка",
    "empty_roster": "пустая часовая корзина",
    "no_rows": "корзина есть, строк стакана нет",
    "no_eligible_rows": "строки есть, ни одна не прошла отбор",
    "eligible_rows": "есть подходящие строки",
    "unknown_inputs": "состав входных данных неизвестен",
}


def decision_diagnostics(db, start, end, placements):
    """Diagnose recorded intents independently of placement receipts and fills."""
    decisions = {
        t: (observed, reason, raw)
        for t, observed, reason, raw in db.execute(
            "SELECT minute,observed_ms,reason,payload FROM decisions "
            "WHERE minute>=? AND minute<? ORDER BY minute",
            (start, end),
        )
    }
    states = Counter()
    missing_receipts = zero_placements = 0
    exceptions = []
    for t in range(start, end):
        source = roster_size = rows = eligible = recorded_reason = None
        state = "missing_decision"
        if t in decisions:
            observed, recorded_reason, raw = decisions[t]
            decision = unpack(raw)
            source = decision.get("source_minute")
            roster = decision.get("roster")
            inputs = decision.get("rows")
            if roster is not None:
                roster_size = len(roster)
            if inputs is not None:
                rows = len(inputs)
                eligible = sum(bool(r.get("eligible", True)) for r in inputs)
            if recorded_reason == "missed_live_deadline" or observed >= t * MINUTE:
                state = "missed_cutoff"
            elif recorded_reason in {
                "unconfirmed_before_boundary",
                "missing_recent_book",
            }:
                state = recorded_reason
            elif recorded_reason != "sealed":
                state = "unknown_inputs"
            elif roster_size is None or rows is None:
                state = "unknown_inputs"
            elif not roster_size:
                state = "empty_roster"
            elif not rows:
                state = "no_rows"
            else:
                state = "eligible_rows" if eligible else "no_eligible_rows"
        states[state] += 1
        quotes = placements.get(t)
        both_zero = quotes is not None and quotes["P"] == quotes["O"] == 0
        missing_receipts += quotes is None
        zero_placements += both_zero
        if state != "eligible_rows" or both_zero or quotes is None:
            exceptions.append(
                dict(
                    minute=t,
                    source_minute=source,
                    state=state,
                    recorded_reason=recorded_reason,
                    roster_count=roster_size,
                    row_count=rows,
                    eligible_count=eligible,
                    placements=quotes,
                )
            )
    return dict(
        input_minutes=dict(states),
        missing_accounting_minutes=missing_receipts,
        confirmed_zero_placement_minutes=zero_placements,
        exceptions=exceptions,
    )


def render_decision_diagnostics(d):
    lines = [
        "",
        "### Решения и пропуски минутного учёта",
        "",
        f"В обеих моделях подтверждено минут без постановок — {d['confirmed_zero_placement_minutes']}. "
        f"Минут без квитанции учёта — {d['missing_accounting_minutes']}. "
        "Постановки здесь считаются по журналу заявок. Исполнения приведены отдельно в итогах периода.",
    ]
    if d["exceptions"]:
        lines.extend(
            [
                "",
                "| Минута UTC | Исходный снимок UTC | Состояние решения | Рынков в корзине / строк / пригодных | Постановки P / O |",
                "|---|---|---|---:|---:|",
            ]
        )
    for row in d["exceptions"]:
        source = row["source_minute"]
        quotes = row["placements"]
        counts = " / ".join(
            fmt(row[k], 0) for k in ("roster_count", "row_count", "eligible_count")
        )
        quote_text = (
            "нет квитанции" if quotes is None else f"{quotes['P']} / {quotes['O']}"
        )
        lines.append(
            f"| {stamp(row['minute'] * MINUTE)[:16]} | {stamp(source * MINUTE)[:16] if source is not None else 'н/д'} | "
            f"{DECISION_STATES[row['state']]} | {counts} | "
            f"{quote_text} |"
        )
    return lines


def render_managed_quotes(data):
    lines = [
        "",
        "### Время котировок в полосе",
        "",
        "Один замер приходится на рынок с размещённой котировкой в минуту, на 30-й секунде. "
        "Положительный собственный балл также подтверждает хотя бы одну сторону в полосе, даже если состав сторон не записан. Доля показывает частоту по известным замерам. Между замерами состояние могло меняться. "
        "Минуты без данных об учёте приведены в покрытии периода.",
        "",
        "| Модель | Котировавшиеся рынко-минуты | В полосе обе / одна / ни одной / состав неизвестен | "
        "Хотя бы одна в полосе / классифицировано | Доля, % | Неизвестно, была ли хоть одна |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, m in data["models"].items():
        b = m["band_at_sample"]
        fraction = b["fraction_any_among_classified"]
        lines.append(
            f"| {k} | {b['quoted_market_minutes']} | {b['both_in']}/{b['one_in']}/{b['neither_in']}/{b['unknown_pair']} | "
            f"{b['any_in']}/{b['classified_any_market_minutes']} | "
            f"{fmt(None if fraction is None else fraction * 100, 1)} | {b['unknown_any']} |"
        )
    lines.extend(
        [
            "",
            "### Отдельные исполнения",
            "",
            "Для каждого исполнения показаны две самостоятельные оценки за вычетом комиссии мейкера. "
            "Оценка по исходу использует выплату за купленную сторону, включая доли, ранее погашенные парой. "
            "Торговый итог выше учитывает погашение один раз. Строки таблицы с пометкой «ранее» содержат "
            "только оценки прежних исполнений, поступившие в этом периоде.",
            "",
            (
                "Основной счёт следит за исходами рынков с открытым инвентарём, неопределённым остатком или ожидаемой переоценкой. "
                "После погашения пары и окончания этих наблюдений исход может остаться неизвестным."
                if data["resolution_tracking"] == "open_inventory_or_pending_marks"
                else "По этому варианту отслеживается исход каждого рынка с исполнением, включая полностью погашенные пары."
            ),
            "",
            "| Модель | Исполнения | Оценка | Известно / пропуск / срок впереди / исход не получен | Известная сумма, $ | Из неё отрицательные, $ |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    for model, m in data["models"].items():
        for group, label in (
            ("current", "в периоде"),
            ("matured_prior_fills", "ранее"),
        ):
            totals = m["fill_valuation_totals"][group]
            for basis, name in (("at_120m", "+120 мин"), ("at_resolution", "исход")):
                total = totals[basis]
                lines.append(
                    f"| {model} | {label} | {name} | {total['known']}/{total['missing']}/{total['pending']}/{total['unobserved']} | "
                    f"{fmt(total['known_pnl_usd'], 4)} | {fmt(total['known_losses_usd'], 4)} |"
                )
    lines.extend(
        [
            "",
            "| Модель | Исполнение | Рынок | Сторона · доли @ цена | +120 минут, $ | Подтверждённый исход, $ |",
            "|---|---|---|---|---:|---:|",
        ]
    )
    terms = {
        "missing": "пропуск",
        "pending": "ожидание",
        "unobserved": "исход ещё не получен",
    }

    def measurement(v):
        if v is None:
            return "—"
        return fmt(v["pnl_usd"], 4) if v["status"] == "known" else terms[v["status"]]

    for cohort, label in (("current", "в периоде"), ("matured_prior_fills", "ранее")):
        for model, row in data["models"].items():
            for fill in row["fill_valuations"][cohort]:
                side = "YES" if fill["outcome"] == 0 else "NO"
                lines.append(
                    f"| {model} · {label} | {fill['fill_id']} · {stamp(fill['fill_ms'])} | {fill['cid']} | "
                    f"{side} · {fmt(fill['size'], 3)} @ {fmt(fill['price'], 4)} | "
                    f"{measurement(fill.get('at_120m'))} | {measurement(fill.get('at_resolution'))} |"
                )
    if not any(any(m["fill_valuations"].values()) for m in data["models"].values()):
        lines.append(
            "| P и O | Нет наблюдавшихся исполнений или новых оценок прежних исполнений | — | — | — | — |"
        )
    return lines


def render_markdown(data):
    """Render one finished six-hour or daily window. No later checkpoint is consulted."""
    coverage, universe = data["coverage"], data["universe"]
    n = data["minutes_expected"]
    lines = [
        f"# C-13 · Бумажный котировщик наград · {VARIANTS[data['variant']]}",
        "",
        f"С {data['start_utc']} до {data['end_exclusive_utc']} (исключая конец). "
        f"Учтено {data['accounted_minutes']}/{n} минут, последняя закрытая граница {data['last_accounted_utc'] or 'н/д'}.",
        "",
        f"Решения {sum(data['decisions'].values())}/{n}, минуты с проверенной публичной лентой "
        f"{coverage.get('public_print_minutes', 0)}/{n}, несовпадения покрытия по рынку и минуте "
        f"{coverage.get('unmatched_market_minutes', 0)}, пропущено сделок в секунду размещения "
        f"{coverage.get('boundary_prints_ignored', 0)}.",
        "",
        "Два независимых бумажных счёта по $200. P моделирует полное исполнение при сделке сквозь цену заявки. "
        "O также допускает сделку ровно по цене заявки. Подтверждённых выплат площадки по счёту нет.",
        "",
        "| За отчётный период, USD, кроме количества | P | O |",
        "|---|---:|---:|",
    ]
    for label, key, digits in (
        ("Расстановки на рынке", "quotes", 0),
        ("Исполнения сторон", "fills", 0),
        ("Из них наблюдавшийся объём меньше бумажной заявки", "smaller_prints", 0),
        ("Доли, погашенные парой", "merged_shares", 3),
        ("Результат завершённых пар", "pair_pnl_usd", 4),
        ("В т. ч. убыток отрицательных пар", "pair_losses_usd", 4),
        (
            "Результат подтверждённых исходов, известная часть",
            "settlement_pnl_known_usd",
            4,
        ),
        ("В т. ч. убыток отрицательных исходов", "settlement_losses_usd", 4),
        ("Исходы с неизвестным остатком", "missing_settlements", 0),
        ("Комиссии мейкера", "maker_fee_usd", 4),
        ("Переоценка открытых позиций за период", "inventory_change_usd", 4),
        ("Торговый результат за период", "trading_pnl_usd", 4),
        ("Модельная награда до порога, известная часть", "gross_known_usd", 4),
        ("Изменение модельной награды после порога $1", "threshold_delta_usd", 4),
        ("Торговый результат + изменение награды после порога", "net_model_usd", 4),
        ("Открытый инвентарь на конец, по себестоимости", "end_inventory_cost_usd", 4),
        ("Бумажный капитал на конец, в резерве", "locked_usd", 4),
        ("Бумажный капитал на конец, свободно", "free_usd", 4),
    ):
        a, b = (fmt(data["models"][k][key], digits) for k in ("P", "O"))
        lines.append(f"| {label} | {a} | {b} |")
    lines.extend(
        [
            "",
            "Торговый результат складывается из пар, расчётов по исходам и изменения переоценки открытого "
            "инвентаря между границами окна с учётом комиссий. Н/д означает, что данных для суммы не хватает.",
            "",
            "### Награда по календарным дням UTC",
            "",
            "Порог $1 действует отдельно на каждый рынок и день UTC. При переходе через порог в сумму за период "
            "попадает ранее накопленная часть этого же дня. Открытый день и пропуски наблюдений оставляют сумму предварительной.",
            "",
            "| UTC · модель | Минуты учтены / в окне | День | Известных / пропущено замеров | До порога, $ | Δ после порога, $ |",
            "|---|---:|---|---:|---:|---:|",
        ]
    )
    for k, m in data["models"].items():
        for d, row in m["utc_days"].items():
            scope = (
                "полный день" if row["full_day_in_report"] else "неполный день в отчёте"
            )
            state = "закрыт по UTC" if row["utc_day_closed"] else "ещё открыт по UTC"
            launch = "" if row["full_day_since_launch"] else ", запуск внутри дня"
            lines.append(
                f"| {d} · {k} | {row['accounted_minutes']}/{row['expected_minutes']} | "
                f"{scope}, {state}{launch} | {row['known_samples']}/{row['missing_samples']} | "
                f"{fmt(row['gross_known_usd'], 4)} | {fmt(row['threshold_delta_usd'], 4)} |"
            )
    for k, m in data["models"].items():
        for d, row in m["utc_days"].items():
            missing = row.get("prior_missing_reward_samples")
            if missing:
                lines.extend(
                    [
                        "",
                        f"{k}, {d} UTC. Рынков с пропусками до начала отчёта — {len(missing)}, "
                        f"пропущенных замеров награды — {sum(missing.values())}. "
                        "От них зависит, достигла ли сумма за рынок $1 до начала отчёта или внутри периода. "
                        "В таблице показано изменение по известным замерам. "
                        "Итог с наградой за период неизвестен.",
                    ]
                )
    lines.extend(
        [
            "",
            "### Покрытие выборки наград на 30-й секунде",
            "",
            "| Модель | Известно / пропущено | Без активной стороны | Точно на границе / последний известный стакан | Возраст последнего стакана, среднее / максимум, с |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for k, m in data["models"].items():
        mean = m["book_age_mean_ms"]
        maximum = m["book_age_max_ms"]
        lines.append(
            f"| {k} | {m['known_samples']}/{m['missing_samples']} | {m['no_live_order']} | "
            f"{m['exact_books']}/{m['previous_books']} | {fmt(None if mean is None else mean / 1000, 3)} / "
            f"{fmt(None if maximum is None else maximum / 1000, 3)} |"
        )
    lines.extend(
        [
            "",
            "Для оценки на 30-й секунде показан возраст использованного публичного стакана. "
            "Чем раньше он получен, тем больше времени, за которое фактическая цена и конкуренция могли измениться.",
            "",
            "### Переоценка исполнений",
            "",
            "Исполнения относятся к периоду по моменту сделки. Используется последняя известная середина YES или её "
            "дополнение для NO. Горизонт округляется вверх до минутной границы. Подходящий прежний стакан "
            "может отставать до 10 минут. Столбец ожидания содержит горизонты за границей отчёта.",
            "",
            "| Модель | Минут | Известно / пропуск / ожидание | Точно / ранее / исход | Макс. отставание цены, с | USD на долю | Всего, $ | Из них отрицательные, $ |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for k, m in data["models"].items():
        for h, v in m["markouts"].items():
            max_age = v["max_age_ms"]
            lines.append(
                f"| {k} | {h} | {v['known']}/{v['missing']}/{v['pending']} | "
                f"{v['boundary']}/{v['previous_10_minutes']}/{v['settlement']} | "
                f"{fmt(None if max_age is None else max_age / 1000, 1)} | {fmt(v['mean_per_share'], 5)} | "
                f"{fmt(v['pnl_usd'], 4)} | {fmt(v['losses_usd'], 4)} |"
            )
    if "decision_diagnostics" in data:
        lines.extend(render_decision_diagnostics(data["decision_diagnostics"]))
    lines.extend(render_managed_quotes(data))
    if "band_replay" in data:
        replay = data["band_replay"]
        lines.extend(
            [
                "",
                f"Положение сторон в полосе восстановлено из сохранённых стаканов и событий. "
                f"С исходным журналом совпали {replay['verified_records']} записей и "
                f"{replay['verified_minutes']} минутных состояний обоих счетов.",
            ]
        )
    lines.extend(
        [
            "",
            "### Открытые позиции на конец периода",
            "",
            "| Модель | Рынок | Доли YES / NO | Себестоимость, $ | Последняя середина YES | Время цены UTC | Переоценка, $ |",
            "|---|---|---:|---:|---:|---|---:|",
        ]
    )
    for k, m in data["models"].items():
        rows = m["open_inventory"]
        if not rows:
            reason = (
                "нет открытых позиций"
                if rows == []
                or m["end_inventory_cost_usd"] == 0
                and m["uncertain_markets"] == []
                else "нет детализации на границе"
            )
            lines.append(f"| {k} | {reason} | — | — | — | — | — |")
        for r in rows or []:
            at = r.get("mark_ms")
            tag = " · остаток неизвестен" if r.get("uncertain") else ""
            lines.append(
                f"| {k} | {r['cid']}{tag} | {fmt(r.get('yes_shares'), 3)} / {fmt(r.get('no_shares'), 3)} | "
                f"{fmt(r.get('cost_usd'), 4)} | {fmt(r.get('mark_yes'), 4)} | "
                f"{stamp(at) if at is not None else 'н/д'} | {fmt(r.get('open_pnl_usd'), 4)} |"
            )
    lines.extend(
        [
            "",
            "### Ширина списка и изменения вознаграждений",
            "",
            f"Минут с публичными данными {universe['minutes_with_public_inputs']}/{n}, полных списков "
            f"{universe['complete_list_minutes']}/{n}.",
            f"Конкуренция наблюдалась в {universe['competition_observed_minutes']}/{n} минут. "
            "Число рынков с пустой полосой и сумма их пулов относятся к рынкам с известным баллом. "
            "При частичном покрытии это нижние границы.",
            "",
            "| По минутам | Наблюдений | Мин. | Среднее | Макс. |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, label in (
        ("listed", "Рынки в списке"),
        ("scored", "Рынки с измеренным чужим баллом"),
        ("unknown", "Рынки с неизвестным баллом"),
        ("zero", "Рынки с баллом 0"),
        ("zero_pool_usd_day", "Сумма пулов при балле 0, $/день"),
        ("lt10", "Рынки с баллом <10"),
        ("lt10_pool_usd_day", "Сумма пулов при балле <10, $/день"),
    ):
        v = universe["observations"].get(key, {})
        lines.append(
            f"| {label} | {v.get('minutes', 0)} | {fmt(v.get('minimum'))} | {fmt(v.get('mean'))} | {fmt(v.get('maximum'))} |"
        )
    for threshold, s in universe["spells"].items():
        desc = "= 0" if threshold == "0" else "< 10"
        lines.extend(
            [
                "",
                f"Чужой балл {desc} — {s['observed_spells']} наблюдавшихся отрезков, "
                f"{s['censored']} с неполными границами. Медиана / максимум наблюдавшейся длины "
                f"{fmt(s['median_observed_minutes'], 1)} / {fmt(s['max_observed_minutes'], 0)} мин.",
            ]
        )
    changes = universe["changes"]
    if universe["minutes_with_public_inputs"]:
        for key, label in (
            ("rate", "изменений ставки"),
            ("removed", "исчезновений из полного списка"),
        ):
            v = changes.get(key, {})
            lines.extend(
                [
                    "",
                    f"За наблюдавшиеся переходы {label} — {v.get('changes', 0)}, рынков — {v.get('markets', 0)}.",
                ]
            )
    lines.extend(
        [
            "",
            "### Наблюдения по котировавшимся рынкам",
            "",
            "| Модель | Рынок | Расстановки / исполнения | Замеры | Средний чужой балл | Средняя доля | Известная награда до порога, $ |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for k, m in data["models"].items():
        for r in m["markets"]:
            lines.append(
                f"| {k} | {r['cid']} | {r['quotes']}/{r['fills']} | {r['samples']} | "
                f"{fmt(r['mean_competitor'], 3)} | {fmt(r['mean_share'], 4)} | {fmt(r['gross_known_usd'], 4)} |"
            )
    if "selection_capital" in data:
        from .selection_capital import markdown as capital_markdown

        lines.extend(["", capital_markdown(data["selection_capital"])])
    if "quote_age_spread" in data:
        from .age_spread import markdown as age_markdown

        lines.extend(["", age_markdown(data["quote_age_spread"])])
    if "exit_depth" in data:
        from .exit_depth import markdown as exit_markdown

        lines.extend(["", exit_markdown(data["exit_depth"])])
    return "\n".join(lines) + "\n"
