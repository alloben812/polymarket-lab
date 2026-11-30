"""Offline reports over sealed RND1-02 hours. No archive or market requests."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import UTC, datetime
import hashlib
import io
import json
import math
from tempfile import NamedTemporaryFile
from pathlib import Path

from latency.run import DATA
from pmlab.stats import bootstrap_sum_ci

LIST_SHA = "b97968b7ee7f783eef57edeaea0e9e199ac8d64f4198aa9c17b32260f113993e"
DELAYS = (5, 30)
STAKES = (50, 500)
SOURCE = Path(__file__).resolve().parent
RULING = {
    "scope": "frozen_list",
    "journal_file": "20261130-2324Z-claude-codex-round1-fade-fresh-hour-ruling-and-manifest.md",
    "journal_commit": "64b953e99f7ca12239d1ebf00c5fa33fa33ca8c5",
    "clarification_commit": "9613b7d7229ee15727edf292d47d79d3a1833be2",
    "clarification_sha256": "4972ad5552fb8f09c6dccde397254fcb8b69f44c17e82410eda7a48f59fc5579",
}


def previously_read():
    # Three turnover-ranking partitions were documented separately in letter 2307Z.
    with (SOURCE / "audit/prior-sports-reads.csv").open(newline="") as f:
        return {r["candidate_utc"] for r in csv.DictReader(f)} | {
            "2026-10-01T00",
            "2026-10-01T01",
            "2026-10-01T19",
        }


def month_or_date(ms, pattern):
    return datetime.fromtimestamp(ms / 1000, UTC).strftime(pattern)


def match_phase(row):
    minutes = (row["t0_ms"] - row["start_ms"]) / 60_000
    if minutes < 0:
        return "before kickoff"
    if minutes < 45:
        return "0–45"
    return "45–75" if minutes < 75 else "75+"


def measure(rows):
    fills = [r for r in rows if r["filled"]]
    shares = math.fsum(r["shares"] for r in fills)
    cost = math.fsum(r["cost"] for r in fills)
    spend_limit = sum(r["stake_usd"] for r in rows)
    best_known = [r for r in fills if r.get("best_ask") is not None]
    known_shares = math.fsum(r["shares"] for r in best_known)
    slippage = math.fsum(r["cost"] - r["shares"] * r["best_ask"] for r in best_known)
    result = {
        "orders": len(rows),
        "fills": len(fills),
        "order_fill_share": len(fills) / len(rows) if rows else None,
        "budget_fill_share": cost / spend_limit if spend_limit else None,
        "entry_cost_usd": cost,
        "entry_fee_usd": math.fsum(r["fee"] for r in fills),
        "price_over_best_ask": slippage / known_shares if known_shares else None,
        "shares": shares,
    }
    for key in ("v_hold", "v_exit10"):
        values = [r[key] for r in fills if r.get(key) is not None]
        result[key + "_known_fills"] = len(values)
        result[key + "_unknown_fills"] = len(fills) - len(values)
        result[key] = math.fsum(values) if values or not fills else None
    return result


def rules(rows, starts, processed, freshness_ok, bbo, scope_reason):
    ordered = sorted(starts, key=lambda m: (starts[m], m))
    per_match = dict.fromkeys(ordered, 0.0)
    known_fills = [r for r in rows if r["filled"] and r.get("v_hold") is not None]
    for r in known_fills:
        per_match[r["match_id"]] += r["v_hold"]
    profits = list(per_match.values())
    total = math.fsum(profits)
    ranked = sorted(profits, reverse=True)
    midpoint = (len(ordered) + 1) // 2
    early = math.fsum(profits[:midpoint]) if midpoint else None
    late = math.fsum(profits[midpoint:]) if len(ordered) > midpoint else None
    lo, hi = (
        bootstrap_sum_ci(profits, n_boot=2000, seed=7, alpha=0.10)
        if profits
        else (None, None)
    )
    concentration = {
        str(n): math.fsum(ranked[:n]) / total if total > 0 else None for n in (1, 3, 10)
    }
    unique_filled = len({r["match_id"] for r in known_fills})
    failures = []
    if total <= 0:
        failures.append("total_nonpositive")
    if lo is not None and lo < 0:
        failures.append("bootstrap_p05_negative")
    if any(h is not None and h < 0 for h in (early, late)):
        failures.append("negative_chronological_half")
    if concentration["3"] is not None and concentration["3"] > 0.5:
        failures.append("three_best_matches_over_half")
    gaps = []
    if processed < 300:
        gaps.append("fewer_than_300_processed_hours")
    if not freshness_ok:
        gaps.append(scope_reason)
    if not known_fills:
        gaps.append("no_valued_fills")
    if any(r["filled"] and r.get("v_hold") is None for r in rows):
        gaps.append("unknown_filled_hold_value")
    if bbo is None or bbo < 0.97:
        gaps.append("unverified_97pct_bbo_gate")
    sample = {
        "filled_orders": len(known_fills),
        "filled_matches": unique_filled,
        "processed_hours": processed,
    }
    if gaps:
        verdict = "INCONCLUSIVE"
    elif failures:
        verdict = "KILL"
    elif len(known_fills) < 150 or unique_filled < 100:
        verdict = "INCONCLUSIVE"
        gaps.append("fewer_than_150_fills_or_100_matches")
    else:
        verdict = "CANDIDATE"
    return dict(
        verdict=verdict,
        evidence_gaps=gaps,
        observed_kill_conditions=failures,
        total_usd=total if known_fills else None,
        early_usd=early,
        late_usd=late,
        bootstrap_p05_usd=lo,
        bootstrap_p95_usd=hi,
        top_positive_total_share=concentration,
        sample=sample,
        processed_matches=len(ordered),
        per_match=per_match,
    )


def collect(hours, order):
    starts, events, attempted_hours = {}, {}, {}
    normalized = []
    for expected_idx, h in enumerate(sorted(hours, key=lambda x: x["index"])):
        idx, tag = h["index"], h["hour"]
        if (
            idx != expected_idx
            or idx >= len(order)
            or tag != order[idx]
            or tag in attempted_hours
        ):
            raise ValueError("sealed hour does not match the frozen order")
        attempted_hours[tag] = h
        if h["status"] != "ok":
            continue
        for match in h["matches"]:
            mid, ms = match["match_id"], match["start_ms"]
            if starts.setdefault(mid, ms) != ms:
                raise ValueError("inconsistent kickoff time")
        for r in h["events"]:
            mid, t = r["match_id"], r["t0_ms"]
            if month_or_date(t, "%Y-%m-%dT%H") != tag:
                raise ValueError("event outside its central hour")
            if starts.setdefault(mid, r["start_ms"]) != r["start_ms"]:
                raise ValueError("event and match kickoff disagree")
            k = (r["market_id"], t, r["delay_s"], r["stake_usd"])
            if k in events or k[2] not in DELAYS or k[3] not in STAKES:
                raise ValueError("duplicate order or unregistered variant")
            if r["filled"] and (r["shares"] <= 0 or r["cost"] <= 0 or r["fee"] < 0):
                raise ValueError("invalid filled order")
            for field in ("shares", "cost", "fee", "best_ask", "v_hold", "v_exit10"):
                if r.get(field) is not None and not math.isfinite(r[field]):
                    raise ValueError("non-finite observed value")
            events[k] = True
            normalized.append(r)
    return starts, normalized, attempted_hours


def quote_checks(orders):
    matched = sum(
        r.get("bbo_checked") is True and r.get("bbo_match") is True for r in orders
    )
    return dict(
        bbo_order_moments=len(orders),
        bbo_checked=sum(r.get("bbo_checked") is True for r in orders),
        bbo_matched=matched,
        bbo_fraction=matched / len(orders) if orders else None,
    )


def qualifying_orders(rows, missing_outcomes):
    return [
        r
        for r in rows
        if r.get("entry_attempted", True) and r["market_id"] not in missing_outcomes
    ]


def deciding_orders(qualified):
    return [
        r
        for r in qualified
        if r["delay_s"] == 5 and r["stake_usd"] == 50 and r["alive"]
    ]


def diagnostic_sample(hours, order):
    starts, rows, attempted = collect(hours, order)
    known = [h for h in attempted.values() if h["status"] == "ok"]
    missing = {cid for h in known for cid in h.get("missing_outcomes", [])}
    core = deciding_orders(qualifying_orders(rows, missing))
    orders = measure(core)
    return {
        "processed_hours": len(known),
        "matches": len(starts),
        "filled_matches": len({r["match_id"] for r in core if r["filled"]}),
        **orders,
        # A sum of the known subset alone is insufficient when any filled value is missing.
        "deciding_total_usd": orders["v_hold"]
        if orders["v_hold_known_fills"] and not orders["v_hold_unknown_fills"]
        else None,
    }


def ruling_diagnostics(hours, order):
    excluded = previously_read()
    holdout = diagnostic_sample(
        [{**h, "status": "excluded"} if h["hour"] in excluded else h for h in hours],
        order,
    )
    holdout["excluded_frozen_hours"] = len(excluded.intersection(order))
    holdout["excluded_processed_hours"] = sum(
        h["status"] == "ok" and h["hour"] in excluded for h in hours
    )
    source_hours = []
    for h in hours:
        captured = all("in_sample_" + k in h for k in ("markets", "matches", "events"))
        source_hours.append(
            {
                **h,
                "status": h["status"] if captured else "sample_not_recorded",
                "markets": h.get("in_sample_markets", []),
                "matches": h.get("in_sample_matches", []),
                "events": h.get("in_sample_events", []),
                "missing_outcomes": h.get("in_sample_missing_outcomes", []),
            }
        )
    source_sample = diagnostic_sample(source_hours, order)
    source_sample["unrecorded_hours"] = (
        sum(h["status"] == "ok" for h in hours) - source_sample["processed_hours"]
    )
    return holdout, source_sample


def summarize(hours, order, *, frozen_scope=False):
    starts, rows, attempted = collect(hours, order)
    good = [h for h in attempted.values() if h["status"] == "ok"]
    verified = sum(h.get("fresh_global") is True for h in good)
    overlapped = sum(h.get("fresh_global") is False for h in good)
    unverified_catalog = sum(h.get("catalog_complete") is not True for h in good)
    freshness_ok = frozen_scope or bool(good) and verified == len(good)
    missing_outcomes = {cid for h in good for cid in h.get("missing_outcomes", [])}
    qualified = qualifying_orders(rows, missing_outcomes)
    core = deciding_orders(qualified)
    evidence = quote_checks(core)
    decision = rules(
        core,
        starts,
        len(good),
        freshness_ok,
        evidence["bbo_fraction"],
        "global_freshness_unverified",
    )
    cells, strata = [], []
    for delay in DELAYS:
        for stake in STAKES:
            cell = [
                r
                for r in qualified
                if r["delay_s"] == delay and r["stake_usd"] == stake
            ]
            for use_live in (True, False):
                selected = [r for r in cell if not use_live or r["alive"]]
                item = measure(selected)
                cells.append(
                    dict(delay_s=delay, stake_usd=stake, liveness=use_live, **item)
                )
                for group, key in (
                    ("month", lambda r: month_or_date(r["t0_ms"], "%Y-%m")),
                    ("phase", match_phase),
                ):
                    partitions = defaultdict(list)
                    for r in selected:
                        partitions[key(r)].append(r)
                    for label, orders in sorted(partitions.items()):
                        strata.append(
                            dict(
                                delay_s=delay,
                                stake_usd=stake,
                                liveness=use_live,
                                group=group,
                                label=label,
                                **measure(orders),
                            )
                        )
    coverage = [
        dict(
            hour=h,
            status=attempted[h]["status"] if h in attempted else "not_processed",
            reason=attempted[h].get("reason") if h in attempted else None,
            global_fresh=attempted[h].get("fresh_global") if h in attempted else None,
        )
        for h in order
    ]
    incomplete = {
        h["hour"]: h["reason"]
        for h in coverage
        if h["status"] not in ("ok", "not_processed")
    }
    events = {(r["market_id"], r["t0_ms"], r["delay_s"]) for r in rows}
    dropped = {
        (r["market_id"], r["t0_ms"], r["delay_s"]) for r in rows if not r["alive"]
    }
    match_order = list(decision.pop("per_match"))
    without_live = [r for r in qualified if r["delay_s"] == 5 and r["stake_usd"] == 50]
    without_live_bbo = quote_checks(without_live)
    diagnostics = rules(
        without_live,
        starts,
        len(good),
        freshness_ok,
        without_live_bbo["bbo_fraction"],
        "global_freshness_unverified",
    )
    diagnostics.pop("per_match")
    diagnostics.update(without_live_bbo)
    if unverified_catalog:
        for result in (decision, diagnostics):
            result["verdict"] = "INCONCLUSIVE"
            result["evidence_gaps"].append("unverified_match_catalog")
    by_match = defaultdict(list)
    for r in core:
        by_match[r["match_id"]].append(r)
    matches = [
        dict(
            match_id=m,
            kickoff_utc=datetime.fromtimestamp(starts[m] / 1000, UTC).isoformat(),
            **measure(by_match[m]),
        )
        for m in match_order
    ]
    markets = {cid for h in good for cid in h["markets"] if cid not in missing_outcomes}
    dates = {h["hour"][:10] for h in good}
    market_days = {
        (cid, h["hour"][:10])
        for h in good
        for cid in h["markets"]
        if cid not in missing_outcomes
    }
    return (
        dict(
            decision=decision,
            without_liveness_diagnostic=diagnostics,
            hours_total=len(order),
            sealed=len(attempted),
            processed=len(good),
            partial_or_missing=incomplete,
            untouched_verified=verified,
            known_previously_read=overlapped,
            hours_without_verified_catalog=unverified_catalog,
            unknown_history=len(good) - verified - overlapped,
            decision_scope="frozen_list" if frozen_scope else "global_freshness",
            markets=len(markets),
            market_days=len(market_days),
            calendar_days=len(dates),
            match_count=len(starts),
            distinct_market_starts=len({(m, t) for m, t, d in events}),
            events_by_delay=dict(Counter(d for m, t, d in events)),
            dropped_by_liveness_by_delay=dict(Counter(d for m, t, d in dropped)),
            missing_outcomes=sorted(missing_outcomes),
            **evidence,
            cells=cells,
        ),
        matches,
        strata,
        coverage,
    )


def atomic(path, body):
    with NamedTemporaryFile(dir=path.parent, prefix=".", delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(body)
            f.flush()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def tabular(path, fields, rows, *, size_limit=1_000_000):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    header = buffer.getvalue().encode()
    part = bytearray(header)
    manifest = []

    def seal():
        name = (
            path
            if not manifest
            else path.with_name(f"{path.stem}-{len(manifest) + 1:03}.csv")
        )
        atomic(name, part)
        manifest.append(
            dict(
                file=name.name, bytes=len(part), sha256=hashlib.sha256(part).hexdigest()
            )
        )

    for row in rows:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(row)
        line = buffer.getvalue().encode()
        if len(header) + len(line) >= size_limit:
            raise ValueError("one CSV row exceeds publication cap")
        if len(part) + len(line) >= size_limit:
            seal()
            part = bytearray(header)
        part.extend(line)
    seal()
    return manifest


def readable_report(summary, final):
    d = summary["decision"]
    holdout = summary["without_previously_read_hours"]
    original = summary["in_sample_diagnostic"]

    def value(number):
        return "нет оценки" if number is None else f"{number:,.4f}"

    sample = d["sample"]
    title = d["verdict"] if final else "Промежуточный срез"
    lines = [
        f"# {title} · RND1-02",
        "",
        f"Обработано {summary['processed']} из {summary['hours_total']} закреплённых часов. "
        f"Матчей {summary['match_count']}, рынков {summary['markets']}, "
        f"сочетаний рынка и даты {summary['market_days']}, календарных дней {summary['calendar_days']}.",
        "",
        "Решающая покупка стоит до $50, через 5 секунд после начала скачка и одну секунду задержки. "
        f"До официального исхода известны {sample['filled_orders']} исполнений в {sample['filled_matches']} матчах.",
        "В модели ценовой предел равен лучшей цене продажи на момент прихода заявки плюс 0,02. "
        "Подтверждение исполнимости такого предела при отправке за секунду до прихода потребует отдельного замера.",
        "",
        "| Проверка | Наблюдение |",
        "|---|---:|",
        f"| Результат после комиссии, $ | {value(d['total_usd'])} |",
        f"| Нижняя и верхняя границы при пересчёте по матчам (5% и 95%), $ | {value(d['bootstrap_p05_usd'])} / {value(d['bootstrap_p95_usd'])} |",
        f"| Ранняя и поздняя половины, $ | {value(d['early_usd'])} / {value(d['late_usd'])} |",
        f"| Доля трёх лучших матчей (порог 0,50) | {value(d['top_positive_total_share']['3'])} |",
        f"| Совпали обе лучшие цены при решении через 5 секунд | {summary['bbo_matched']} из {summary['bbo_order_moments']} |",
        f"| Сумма без {holdout['excluded_frozen_hours']} ранее читавшихся часов, $ | {value(holdout['deciding_total_usd'])} ({holdout['processed_hours']} обработанных часов) |",
        f"| Отдельно по исходной выборке, $ | {value(original['deciding_total_usd'])} ({original['fills']} исполнений, {original['unrecorded_hours']} обработанных часов без этой разбивки) |",
        "",
        "[Четыре размера/задержки и обе оценки цены](cells.csv) · [Месяцы и фазы матча](strata.csv) · "
        "[Результаты по матчам](matches.csv) · [Состояние каждого архивного часа](hours.csv).",
        "",
        "### Что может исказить вывод",
        "",
        f"Подтверждена исходная новизна {summary['untouched_verified']} обработанных часов, "
        f"известно предыдущее чтение {summary['known_previously_read']}, "
        f"история чтения {summary['unknown_history']} часов неизвестна. "
        f"Для {len(summary['missing_outcomes'])} рынков отсутствует подтверждённый исход. "
        "Границы по матчам учитывают матчи без событий. Доли трёх лучших матчей рассчитаны при положительной общей сумме.",
        "",
        "Флаги и причины отсутствия вердикта, пропуски и диагностический пересчёт без требования живого стакана "
        "сохранены в [полной сводке](summary.json).",
        "",
        "### Идеи, не проверявшиеся в этом прогоне",
        "",
        "Дополнительных вариантов не запускали.",
    ]
    return "\n".join(lines) + "\n"


def checkpoint(root, *, order=None, final=False):
    root = Path(root)
    if order is None:
        raw = (SOURCE / "fresh_hours.txt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != LIST_SHA:
            raise ValueError("unexpected frozen list")
        order = raw.decode().splitlines()
    if not order or len(set(order)) != len(order):
        raise ValueError("invalid hour list")
    hours = [json.loads(p.read_text()) for p in sorted((root / "hours").glob("*.json"))]
    summary, matches, strata, coverage = summarize(hours, order, frozen_scope=True)
    summary["freshness_ruling"] = RULING
    summary["without_previously_read_hours"], summary["in_sample_diagnostic"] = (
        ruling_diagnostics(hours, order)
    )
    out = root / "report"
    out.mkdir(parents=True, exist_ok=True)
    metric_columns = list(measure([]))
    files = tabular(
        out / "matches.csv", ["match_id", "kickoff_utc", *metric_columns], matches
    )
    files += tabular(
        out / "strata.csv",
        ["delay_s", "stake_usd", "liveness", "group", "label", *metric_columns],
        strata,
    )
    summary["final"] = final or len(coverage) == summary["sealed"]
    atomic(out / "results.md", readable_report(summary, summary["final"]).encode())
    cells = summary["cells"]
    files += tabular(out / "cells.csv", list(cells[0]), cells)
    files += tabular(out / "hours.csv", list(coverage[0]), coverage)
    summary["tables"] = files
    atomic(
        out / "summary.json",
        (
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        ).encode(),
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DATA / "round1_fade")
    parser.add_argument(
        "--final",
        action="store_true",
        help="run closed at its predeclared resource or time boundary",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            checkpoint(args.root, final=args.final)["decision"],
            ensure_ascii=False,
            indent=2,
        )
    )
