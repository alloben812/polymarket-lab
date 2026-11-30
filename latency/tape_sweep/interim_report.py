"""Publish the frozen rank-prefix tape estimate and the separately labelled audit variant."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import time

from . import fetch, sensitivity

WEEKS = 90 / 7
META_KEYS = (
    "r_eff",
    "markets",
    "rows_seen",
    "rows_retained",
    "started_utc",
    "calculated_utc",
    "elapsed_minutes",
)
MEASURES = ("turnover", "stale_profit", "UB", "R1", "R2")


def encoded(value, **kwargs):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, **kwargs)


def selection(stage, sample, universe, meta):
    by_id = {m["cid"]: m for m in sample}
    if len(by_id) != len(sample) or meta["markets"] != len(sample):
        raise ValueError("rank-prefix sample is not unique or complete")
    ranks = defaultdict(set)
    counts = defaultdict(Counter)
    seen = set()
    group = defaultdict(list)
    for m in sample:
        fam, part = m["fam"], m["part"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", fam) or part not in {"early", "late"}:
            raise ValueError("invalid family or time split")
        ranks[fam].add(m["rank"])
        counts[fam][part + "_markets"] += 1
        group[fam].append(m)
    families = universe["families"]
    if set(group) != set(families):
        raise ValueError("all families must enter the same effective rank")
    for f, markets in group.items():
        upto = min(meta["r_eff"], families[f]["sample_markets"])
        if len(markets) != upto or ranks[f] != set(range(1, upto + 1)):
            raise ValueError("noncontiguous or duplicated family ranks")
    with (stage / "tapes/status.jsonl").open() as source:
        for line in source:
            status = json.loads(line)
            cid = status["cid"]
            if cid not in by_id:
                if status["rank"] > meta["r_eff"]:
                    continue
                raise ValueError("unexpected market in the frozen prefix")
            m = by_id[cid]
            if (
                cid in seen
                or (m["fam"], m["rank"]) != (status["fam"], status["rank"])
                or not 0 <= status["rows"] <= fetch.RETAIN
            ):
                raise ValueError("invalid or duplicated frozen tape status")
            counts[m["fam"]][m["part"] + "_rows"] += status["rows"]
            seen.add(cid)
    if (
        seen != by_id.keys()
        or sum(c["early_rows"] + c["late_rows"] for c in counts.values())
        != meta["rows_retained"]
    ):
        raise ValueError("frozen row counts do not match the selected tapes")
    return group, counts


def rule_checks(cell):
    period = cell["early"] > 0 and cell["late"] > 0 and cell["ci90"][0] > 0
    concentration = (cell["top_cluster_share"] or 1) <= 0.30 and cell[
        "clusters_filled"
    ] >= 10
    return dict(
        early_usd=cell["early"],
        late_usd=cell["late"],
        total_usd=cell["pnl"],
        weekly_usd=cell["per_week"],
        ci90_total_usd=cell["ci90"],
        largest_cluster_share=cell["top_cluster_share"],
        clusters_filled=cell["clusters_filled"],
        orders_filled=cell["orders_filled"],
        events_tried=cell["events_tried"],
        condition_2=period,
        condition_3=concentration,
    )


def enrich(row, markets, counts, family):
    # The frozen output's only per-participant tokens are the 'w' fields in top3_wallets.
    row = dict(
        row,
        top3_wallets=[
            {k: v[k] for k in ("profit", "median_dt", "prints")}
            for v in row["top3_wallets"]
        ],
    )
    vol = sum(m.get("vol") or 0 for m in markets)
    if (
        not isfinite(vol)
        or vol < 0
        or row["markets"] != len(markets)
        or row["volume_of_markets"] != round(vol)
        or row["volume_in_family"] != family["volume"]
        or row["rows"] != counts["early_rows"] + counts["late_rows"]
    ):
        raise ValueError(
            "family count, volume or row coverage differs from the selected prefix"
        )
    scale = family["volume"] / vol if vol > 0 and family["volume"] > 0 else None
    totals = {
        "turnover": row["stale_usd_after5s"],
        "stale_profit": row["stale_profit_after5s"],
    }
    cells = {r: row["sims"][f"{r}|5|50|1"] for r in ("UB", "R1", "R2")}
    totals.update({r: c["pnl"] for r, c in cells.items()})
    weekly = {
        r: dict(
            sample_total=x,
            sample_per_week=x / WEEKS,
            family_per_week_volume_scaled=x / WEEKS * scale
            if scale is not None
            else None,
        )
        for r, x in totals.items()
    }
    checks = {r: rule_checks(cells[r]) for r in ("R1", "R2")}
    ok1 = row["stale_profit_after5s_per_week"] >= 25
    candidate = ok1 and any(
        x["condition_2"] and x["condition_3"] for x in checks.values()
    )
    if (
        candidate != row["decision"]["pass"]
        or ok1 != row["decision"]["after5s_ge_25_per_week"]
    ):
        raise ValueError("reconstructed decisions differ from frozen decisions")
    row.update(
        selected_gamma_volume=vol,
        volume_multiplier=scale,
        weekly_usd=weekly,
        period_coverage={
            k: counts[k]
            for k in ("early_markets", "late_markets", "early_rows", "late_rows")
        },
        rule_checks=checks,
    )
    return row


def fmt(value):
    return "—" if value is None else f"{value:.2f}"


def sections(rows):
    candidates, observe, no_early, no_trades = [], {}, [], []
    for row in sorted(rows, key=lambda r: r["family"]):
        f = row["family"]
        if row["decision"]["pass"]:
            candidates.append(f)
        elif row["decision"]["after5s_ge_25_per_week"]:
            observe[f] = row["rule_checks"]
        cover = row["period_coverage"]
        if not cover["early_markets"]:
            no_early.append(f)
        elif not cover["early_rows"]:
            no_trades.append(f)
    return dict(
        all_three=candidates,
        only_condition_1=observe,
        no_early_markets=no_early,
        early_markets_but_no_prints=no_trades,
    )


def main_table(header, rows, groups):
    lines = [
        header,
        "",
        "Суммы даны в долларах за неделю. В каждой паре указаны результат на выбранных рынках и оценка всего семейства. Для оценки умножили точную недельную сумму выборки на отношение полного оборота Gamma к обороту выбранных рынков. Выбраны крупнейшие рынки. Для Up/Down площадка может указывать оборот в акциях. Порог решения применяется к выборке.",
        "",
        "Оборот относится к подходящим сделкам через 5–600 секунд. Расчётная прибыль тейкеров оценивает эти сделки по последующей цене с комиссией. UB использует будущую информацию и задаёт потолок. R1 и R2 моделируют заявку $50 с задержкой 5 секунд и половиной показанного объёма сделки.",
        "",
        "Замороженный отбор s3 допускает подтверждение скачка вплоть до десятой секунды после начала. Лимит R1/R2 при задержке 5 секунд опирается на уже известные к пятой секунде цены, но само включение события может зависеть от последующих пяти секунд. Кандидату требуется отдельная проверка на других рынках по стаканам с сигналом, полностью известным к моменту решения.",
        "",
        "| Семейство | Оборот 5+ с, выборка / оценка | Прибыль тейкеров 5+ с, выборка / оценка | UB, потолок, выборка / оценка | R1, выборка / оценка | R2, выборка / оценка |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        vals = []
        for k in MEASURES:
            m = row["weekly_usd"][k]
            vals.append(
                fmt(m["sample_per_week"])
                + " / "
                + fmt(m["family_per_week_volume_scaled"])
            )
        lines.append("| " + " | ".join([row["family"], *vals]) + " |")

    def listed(names):
        return ", ".join(names) or "нет"

    lines.extend(
        [
            "",
            "## Проверка условий",
            "",
            "Все три условия прошли: " + listed(groups["all_three"]) + ".",
            "Порог расчётной прибыли тейкеров пройден, дальнейшие условия не пройдены: "
            + listed(groups["only_condition_1"])
            + ".",
            "Семейств без ранних рынков: "
            + str(len(groups["no_early_markets"]))
            + " ("
            + listed(groups["no_early_markets"])
            + ").",
            "Семейств с ранними рынками, но без единой ранней записи ленты: "
            + str(len(groups["early_markets_but_no_prints"]))
            + " ("
            + listed(groups["early_markets_but_no_prints"])
            + ").",
            "",
            "По R1 и R2 финансовые показатели в этой таблице даны за соответствующую половину периода или за весь период. Интервал 90% построен по кластерам.",
            "",
            "| Семейство | Правило | Ранняя / поздняя, $ | 90% интервал суммы, $ | Доля крупнейшего кластера | Кластеров с исполнениями | Исполнено / попыток | Условие 2 / 3 |",
            "|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for f, d in groups["only_condition_1"].items():
        for r, c in d.items():
            share = c["largest_cluster_share"]
            lo, hi = c["ci90_total_usd"]
            a, b = ("да" if c[k] else "нет" for k in ("condition_2", "condition_3"))
            lines.append(
                f"| {f} | {r} | {fmt(c['early_usd'])} / {fmt(c['late_usd'])} | [{fmt(lo)}, {fmt(hi)}] | "
                + ("—" if share is None else f"{share:.1%}")
                + f" | {c['clusters_filled']} | {c['orders_filled']} / {c['events_tried']} | {a} / {b} |"
            )
    return "\n".join(lines) + "\n\n"


def publish(stage: Path, sample, universe, meta):
    """Publish a fully verified bundle. Consumers verify the manifest published last."""
    stage = Path(stage)
    info = {k: meta[k] for k in META_KEYS}
    info.update(status="промежуточно", row_cap=fetch.RETAIN, estimator_commit=fetch.PIN)
    out = stage / "out"
    frozen = json.loads((out / "families.json").read_text())
    summary = json.loads((out / "summary.json").read_text())
    if (
        summary["r_eff"] != info["r_eff"]
        or summary["markets_used"] != info["markets"]
        or summary["markets_failed"]
        or summary["rows"] != info["rows_retained"]
        or info["rows_seen"] < info["rows_retained"]
    ):
        raise ValueError(
            "interim cutoff or aggregate counts disagree with the frozen report"
        )
    group, counts = selection(stage, sample, universe, info)
    if len(frozen) != len(group) or {r["family"] for r in frozen} != group.keys():
        raise ValueError("frozen report is missing families")
    rows = [
        enrich(
            r,
            group[r["family"]],
            counts[r["family"]],
            universe["families"][r["family"]],
        )
        for r in frozen
    ]
    groups = sections(rows)
    if set(groups["all_three"]) != set(summary["families_passing"]):
        raise ValueError("frozen candidates differ")
    header = (
        f"# Промежуточно · r_eff={info['r_eff']} · {info['markets']} рынков · "
        + f"{info['rows_seen']} записей API · {info['rows_retained']} в расчёте · {info['calculated_utc']}"
    )
    with TemporaryDirectory(dir=stage) as td:
        temp = Path(td)
        sub_universe = dict(
            universe,
            families={
                f: dict(
                    u,
                    sample_markets=len(group[f]),
                    sample_volume=round(sum(m.get("vol") or 0 for m in group[f])),
                )
                for f, u in universe["families"].items()
            },
        )
        t0 = time.monotonic()

        def checkpoint():
            fetch.sleep_to(fetch.exclusion_until(time.time(), safety=15))

        with closing(
            sqlite3.connect(
                (fetch.DATA / "state.sqlite").as_uri() + "?mode=ro", uri=True, timeout=8
            )
        ) as db:
            db.execute("PRAGMA query_only=ON")
            sensitivity.write_report(db, sample, sub_universe, temp, checkpoint)
        audit_minutes = (time.monotonic() - t0) / 60
        docs = {
            "families_interim.json": '{"metadata":'
            + encoded(info)
            + ',\n"families":'
            + encoded(rows, indent=1)
            + "}\n",
            "tables_interim.md": main_table(header, rows, groups)
            + (out / "tables.md").read_text(),
            "sensitivity_interim.md": header
            + "\n\n"
            + (temp / "sensitivity.md").read_text(),
            "sensitivity_interim.json": '{"metadata":'
            + encoded(info)
            + ',\n"post_hoc":'
            + (temp / "sensitivity.json").read_text().strip()
            + "}\n",
        }
        hashes = {}
        for name, body in docs.items():
            (temp / name).write_text(body, encoding="utf-8")
            hashes[name] = sha256((temp / name).read_bytes()).hexdigest()
        manifest = dict(
            metadata=info,
            **groups,
            files_sha256=hashes,
            sensitivity_elapsed_minutes=round(audit_minutes, 3),
            published_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        name = "interim_manifest.json"
        (temp / name).write_text(encoded(manifest, indent=1) + "\n")
        for filename in [*docs, name]:
            (temp / filename).replace(fetch.HERE / filename)
        return manifest
