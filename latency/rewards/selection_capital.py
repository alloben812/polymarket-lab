"""Replay the first quote refresh of each UTC hourly selection against its paper ledger."""

import argparse
import json
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime

from .quoter_engine import MINUTE, initial_state, step
from .quoter_store import unpack
from .quoter_variants import verify_decision

CASH = "insufficient_free_capital"
MISSING_INPUTS = {"missing_priced_row", "invalid_quote_inputs"}


def selection(db, tick, variant):
    raw = db.execute(
        "SELECT observed_ms,reason,payload FROM decisions WHERE minute=?", (tick,)
    ).fetchone()
    result = dict(minute=tick, status="missing_decision", roster=None)
    if raw is None:
        return result, None
    observed, reason, blob = raw
    d = unpack(blob)
    if reason != "sealed":
        result["status"] = reason
    elif d.get("ranked_minute") != tick:
        result["status"] = "missing_ranking"
    elif any(
        d.get(k) is None for k in ("evaluated_ms", "roster", "rows", "list_complete")
    ):
        result["status"] = "missing_decision_inputs"
    else:
        verify_decision(db, tick, blob, observed, reason, variant)
        roster = d["roster"]
        result.update(roster=roster, source_minute=d.get("source_minute"))
        if not d["list_complete"]:
            if roster:
                raise ValueError(
                    f"selected markets from incomplete reward lists at {tick}"
                )
            result["status"] = "incomplete_reward_lists"
        elif not roster:
            result["status"] = "empty_after_filters"
        else:
            if len(set(roster)) != len(roster) or any(
                r["cid"] not in roster for r in d["rows"]
            ):
                raise ValueError(f"invalid ranked roster at {tick}")
            result["status"] = "missing_accounting"
            details = {
                r["cid"]: r.get("reason")
                for r in d["rows"]
                if not r.get("eligible", True)
            }
            if details:
                result["ineligible_row_reasons"] = details
            return result, d["rows"]
    return result, None


def totals(calendar, model):
    counts, coverage = Counter(), Counter()
    affected = 0
    for rank in calendar:
        outcomes = rank.get("outcomes", {}).get(model)
        if outcomes is None:
            coverage[rank["status"]] += 1
            continue
        reasons = Counter(outcomes.values())
        counts.update(reasons)
        affected += reasons[CASH] > 0
        missing = sum(reasons[k] for k in MISSING_INPUTS)
        if missing == len(outcomes):
            coverage["no_measurable_candidates"] += 1
        elif missing:
            coverage["partially_measured"] += 1
        else:
            coverage["fully_measured"] += 1
    return dict(
        scheduled_hours=len(calendar),
        hours_with_cash_skips=affected,
        market_selections_skipped_for_cash=counts[CASH],
        fully_measured_nonempty_hours=coverage["fully_measured"],
        partly_measured_hours=coverage["partially_measured"],
        empty_after_filters_hours=coverage["empty_after_filters"],
        unmeasurable_hours=len(calendar)
        - sum(
            coverage[k]
            for k in ("fully_measured", "partially_measured", "empty_after_filters")
        ),
        hour_status_counts=dict(coverage),
        market_outcome_counts=dict(counts),
    )


def report(db, start, end, *, campaign_start, variant):
    """Count selected market × ranking once, preserving the actual event order and missing hours."""
    if (
        not 0 <= campaign_start <= start < end
        or end * MINUTE > time.time_ns() // 1_000_000
    ):
        raise ValueError("invalid or unfinished reporting interval")
    if variant not in {"A", "B", "V"}:
        raise ValueError("unknown paper variant")
    calendar = list(range(start + (-start) % 60, end, 60))
    launch = campaign_start if start == campaign_start and start % 60 else None
    ranks, candidates = {}, {}
    for tick in ([launch] if launch is not None else []) + calendar:
        ranks[tick], rows = selection(db, tick, variant)
        if rows is not None:
            candidates[tick] = rows
    state = initial_state(200)
    expected = campaign_start
    for tick, raw, audit in db.execute(
        "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<=? ORDER BY minute",
        (campaign_start, max(candidates, default=campaign_start - 1)),
    ):
        # A later balance cannot establish the historical free capital across an absent receipt.
        if tick != expected:
            if tick in candidates:
                ranks[tick]["status"] = "missing_prior_accounting"
            continue
        expected += 1
        admissions = None
        replayed = []
        for event in unpack(audit)["inputs"]:
            capture = tick in candidates and event["kind"] == "refresh"
            if capture:
                if (
                    admissions is not None
                    or event["ts_ms"] != tick * MINUTE
                    or event["markets"] != candidates[tick]
                ):
                    raise ValueError(
                        f"refresh differs from the stamped ranking at {tick}"
                    )
                admissions = {"P": {}, "O": {}}
            replayed.extend(
                step(state, event, admissions=admissions if capture else None)
            )
        if replayed != unpack(raw):
            raise ValueError(f"replayed records differ at {tick}")
        if admissions is not None:
            rank = ranks[tick]
            rank["status"] = "accounted"
            rank["outcomes"] = {
                model: {
                    cid: reasons.get(cid, "missing_priced_row")
                    for cid in rank["roster"]
                }
                for model, reasons in admissions.items()
            }
        elif tick in candidates:
            ranks[tick]["status"] = "missing_refresh"
    hours = [ranks[t] for t in calendar]
    return dict(
        start_minute=start,
        end_exclusive_minute=end,
        variant=variant,
        models={model: totals(hours, model) for model in ("P", "O")},
        calendar_selections=hours,
        off_hour_launch=ranks.get(launch),
    )


def markdown(data):
    lines = [
        "### Свободные средства при часовом отборе",
        "",
        "| Модель | Отборы с отказом за капитал / календарные отборы | Пропущено рынков за капитал | Полностью / частично измерено непустых отборов | Пустая корзина по фильтрам | Неизмеримо |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for model, m in data["models"].items():
        lines.append(
            f"| {model} | {m['hours_with_cash_skips']}/{m['scheduled_hours']} | "
            f"{m['market_selections_skipped_for_cash']} | {m['fully_measured_nonempty_hours']}"
            f" / {m['partly_measured_hours']} | {m['empty_after_filters_hours']} | {m['unmeasurable_hours']} |"
        )
    lines += [
        "",
        "Считается первая расстановка после отбора. Один рынок может расходовать резерв "
        "в разные часы и учитывается в каждом таком отборе отдельно. При частичном покрытии "
        "учтены только подтверждённые отказы. Свободные деньги зависят от прежних позиций, "
        "неопределённых резервов, реализованных убытков и размера резервов новых котировок. "
        "Пустая корзина по фильтрам означает, что никто не прошёл отбор на доступных данных.",
        "",
    ]
    other_rows = []
    for reason, label in (
        (
            "remaining_side_outside_band",
            "При старой позиции недостающая сторона вне полосы",
        ),
        ("uncertain_previous_inventory", "Остаток старой позиции неизвестен"),
        ("already_settled", "Исход уже рассчитан"),
        ("ineligible", "Рынок перестал удовлетворять условиям"),
        ("not_selected", "Строка исключена до проверки лимита"),
        ("missing_priced_row", "Для выбранного рынка нет своевременной строки с ценой"),
        ("invalid_quote_inputs", "Цена или параметры котировки непригодны"),
    ):
        counts = [
            m["market_outcome_counts"].get(reason, 0) for m in data["models"].values()
        ]
        if any(counts):
            other_rows.append(f"| {label} | {counts[0]} | {counts[1]} |")
    if other_rows:
        lines.extend(
            [
                "| Другие причины пропуска выбранного рынка | P | O |",
                "|---|---:|---:|",
                *other_rows,
            ]
        )
    if launch := data["off_hour_launch"]:
        when = datetime.fromtimestamp(launch["minute"] * 60, UTC).strftime("%H:%M")
        if launch.get("outcomes"):
            counts = [
                sum(v == CASH for v in launch["outcomes"][m].values())
                for m in ("P", "O")
            ]
            lines += [
                "",
                f"Отдельный старт {when} UTC. Выбрано рынков {len(launch['roster'])}, "
                f"подтверждённых отказов за капитал P {counts[0]}, O {counts[1]}.",
            ]
        else:
            lines += [
                "",
                f"Отдельный старт {when} UTC. Статус в журнале расчёта — {launch['status']}.",
            ]
    return "\n".join(lines)


if __name__ == "__main__":
    from .age_spread import read_only
    from .quoter import HOME, read
    from .quoter_variants import account_home

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--strategy", choices=["A", "B", "V"], required=True)
    cli.add_argument("--end-exclusive-minute", type=int, required=True)
    args = cli.parse_args()
    home = account_home(HOME, args.strategy)
    start = read(home / "campaign.json")["start_minute"]
    with closing(read_only(home / "paper.sqlite")) as db:
        db.execute("BEGIN")
        result = report(
            db,
            start,
            args.end_exclusive_minute,
            campaign_start=start,
            variant=args.strategy,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
