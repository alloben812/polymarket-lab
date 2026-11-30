"""Post-hoc C-8 sensitivity: only include jumps established by the +5s decision."""

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

from . import fetch, finalize, interim
from .interim_report import rule_checks

RULES = ("R1", "R2")
DECISION_SECONDS = 5


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def estimator(script):
    # Load the user's pinned offline calculation without invoking its CLI.
    saved_argv = sys.argv
    try:
        sys.argv = [str(script), "unused-sample", "unused-tapes", "unused-events"]
        spec = importlib.util.spec_from_file_location("frozen_c8_s3", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.argv = saved_argv
    if module.JUMP_WIN != 10 or module.GAP_AFTER != 600 or module.JUMP != 0.10:
        raise ValueError("unexpected frozen event rule")
    module.JUMP_WIN = DECISION_SECONDS
    yield module


def tape(db, cid, retained):
    # Frozen export stores newest-first API ties stably; frozen s3 reverses that
    # sequence and re-sorts on stamp before detecting events.
    rows = []
    for (blob,) in db.execute(
        "SELECT data FROM pages WHERE cid=? AND data IS NOT NULL ORDER BY page", (cid,)
    ):
        rows.extend(json.loads(gzip.decompress(blob)))
    if len(rows) != retained or retained > fetch.RETAIN:
        raise ValueError("retained tape differs from the frozen rank snapshot")
    rows.reverse()
    rows.sort(key=lambda r: r[0])
    return rows


def compare(current, original):
    if set(current) != set(original) or len(current) != 82:
        raise ValueError("expected the same 82 families")
    families = {}
    for name in sorted(current):
        pair = {}
        for source, row in (("frozen", original[name]), ("causal", current[name])):
            checks = {r: rule_checks(row["sims"][f"{r}|5|50|1"]) for r in RULES}
            cond1 = row["stale_profit_after5s_per_week"] >= 25
            passes = cond1 and any(
                c["condition_2"] and c["condition_3"] for c in checks.values()
            )
            if row["decision"]["pass"] != passes:
                raise ValueError("reconstructed rule differs from the estimator")
            pair[source] = dict(
                events=row["events"],
                condition_1=cond1,
                stale_profit_after5s_weekly=row["stale_profit_after5s_per_week"],
                passes=passes,
                rules=checks,
            )
        if (
            current[name]["rows"] != original[name]["rows"]
            or current[name]["markets"] != original[name]["markets"]
        ):
            raise ValueError("market or tape counts changed")
        families[name] = dict(markets=current[name]["markets"], **pair)
    return families


def run(rank):
    os.umask(0o077)
    os.nice(15)
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[key] = "1"
    baseline = fetch.DATA / ("interim" if rank == 114 else "analysis")
    out = baseline / "out"
    src = baseline / ("full-sample.json" if rank == 114 else "sample.json")
    summary = finalize.loadfile(out / "summary.json")
    sample = finalize.loadfile(src)
    selected = {m["cid"]: m for m in sample if m["rank"] <= rank}
    original = {r["family"]: r for r in finalize.loadfile(out / "families.json")}
    if (
        summary["r_eff"] != rank
        or summary["markets_used"] != len(selected)
        or summary["markets_failed"]
        or summary["families"] != 82
    ):
        raise ValueError("primary frozen calculation is incomplete")
    stage = fetch.DATA / f"causal-r{rank}"
    stage.mkdir(exist_ok=True)
    log = stage / "status.json"

    def state(phase, **fields):
        fetch.atomic_json(
            log, dict(phase=phase, pid=os.getpid(), at=utc(), rank=rank, **fields)
        )

    with (stage / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        started = utc()
        event_counts = retained_rows = 0
        state("starting", markets=len(selected))
        try:
            s3 = stage / "s3_events.py"
            s4 = stage / "s4_report.py"
            for script in (s3, s4):
                script.write_bytes(fetch.blob(script.name))
            if finalize.disk_used() + 300_000_000 >= fetch.DISK_BUDGET:
                raise ValueError("disk budget insufficient for post-hoc stage")
            target = stage / "events.jsonl.gz"
            tmp = target.with_suffix(".tmp")
            status = baseline / "tapes/status.jsonl"
            market_ids = set()
            with (
                closing(interim.readonly()) as db,
                estimator(s3) as engine,
                gzip.open(tmp, "wt", compresslevel=1) as dst,
                status.open() as st,
            ):
                for line in st:
                    rec = json.loads(line)
                    if rec["rank"] > rank:
                        continue
                    cid = rec["cid"]
                    if (
                        cid not in selected
                        or cid in market_ids
                        or rec["fam"] != selected[cid]["fam"]
                        or rec["rank"] != selected[cid]["rank"]
                    ):
                        raise ValueError("bad frozen market selection")
                    market_ids.add(cid)
                    fetch.sleep_to(fetch.exclusion_until(time.time(), safety=15))
                    events = engine.market_events(
                        selected[cid], tape(db, cid, rec["rows"]), rec["truncated"]
                    )
                    for e in events:
                        dst.write(json.dumps(e, separators=(",", ":")) + "\n")
                    event_counts += len(events)
                    retained_rows += rec["rows"]
                    if len(market_ids) % 250 == 0:
                        state(
                            "events",
                            completed=len(market_ids),
                            markets=len(selected),
                            events=event_counts,
                        )
            if market_ids != selected.keys() or retained_rows != summary["rows"]:
                raise ValueError("incomplete post-hoc coverage")
            tmp.replace(target)
            state("statistics", completed=len(market_ids), events=event_counts)
            calc = stage / "out"
            calc.mkdir(exist_ok=True)
            fetch.atomic_json(
                calc / "universe.json", finalize.loadfile(out / "universe.json")
            )
            finalize.frozen_call(s4, (src, baseline / "tapes", target, calc), stage)
            result = finalize.loadfile(calc / "summary.json")
            for key in ("r_eff", "markets_used", "rows", "families", "markets_failed"):
                if result[key] != summary[key]:
                    raise ValueError("post-hoc estimator cohort differs")
            if result["events"] != event_counts:
                raise ValueError("post-hoc event count differs")
            families = compare(
                {r["family"]: r for r in finalize.loadfile(calc / "families.json")},
                original,
            )
            data = dict(
                pre_registered=False,
                r_eff=rank,
                estimator_commit=fetch.PIN,
                delay_s=DECISION_SECONDS,
                budget_usd=50,
                cap=fetch.RETAIN,
                markets=len(selected),
                rows=retained_rows,
                started_utc=started,
                completed_utc=utc(),
                frozen_events=summary["events"],
                causal_events=event_counts,
                frozen_candidates=sorted(summary["families_passing"]),
                causal_candidates=sorted(result["families_passing"]),
                families=families,
            )
            publish(data, stage)
            state("published", markets=len(selected), events=event_counts)
            print(
                json.dumps(
                    {k: v for k, v in data.items() if k != "families"},
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except BaseException as exc:
            state("error", reason=type(exc).__name__)
            raise


def publish(data, stage):
    # Markdown and JSON share the same checksum-stamped measurement.
    rank = data["r_eff"]
    root = f"causal_r{rank}"
    body = (
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=1) + "\n"
    ).encode()
    checksum = hashlib.sha256(body).hexdigest()
    md = table(data, checksum)
    with TemporaryDirectory(dir=stage) as td:
        td = Path(td)
        for suffix, raw in (("json", body), ("md", md.encode())):
            dest = fetch.HERE / (root + "." + suffix)
            tmp = td / dest.name
            tmp.write_bytes(raw)
            tmp.replace(dest)


def table(data, digest):
    old = set(data["frozen_candidates"])
    new = set(data["causal_candidates"])

    def names(items):
        return ", ".join(sorted(items)) or "нет"

    def amount(x):
        return f"{x:.2f}"

    def yes(x):
        return "да" if x else "нет"

    def winners(item):
        return (
            "/".join(
                r
                for r, c in item["rules"].items()
                if c["condition_2"] and c["condition_3"]
            )
            or "—"
        )

    out = [
        f"# C-8 · причинная проверка на пятой секунде · ранг {data['r_eff']} · не записано заранее",
        "",
        f"На {data['markets']} рынках из {len(data['families'])} семейств рассмотрено {data['rows']} строк ленты. При исходном отборе на десяти секундах было {data['frozen_events']} событий, при отборе на пяти — {data['causal_events']}. Все три условия прошли {len(old)} семейства при исходном отборе и {len(new)} при отборе на пяти секундах.",
        "",
        f"- Сохранили статус кандидата: {names(old & new)}.",
        f"- Перестали проходить все три условия: {names(old - new)}.",
        f"- Новые кандидаты: {names(new - old)}.",
        "",
        "Начало события t₀ — первая сделка с отклонением не менее 0,03 от предшествующего устойчивого уровня. В этом варианте к t₀ + 5 с в выбранном направлении должна пройти сделка с отклонением не менее 0,10. Граничная секунда входит в окно. Кандидат, который не достиг порога к пятой секунде, не запускает паузу на 600 с. Более поздняя сделка может сама стать новым t₀ после пересчёта её предшествующего уровня. Поэтому отбор и объединение событий в кластеры повторены по исходным лентам.",
        "",
        "R1 и R2 выбирают лимиты по сделкам до t₀ + 5 с включительно. Оба правила моделируют заявку $50 с задержкой площадки, используют до половины наблюдаемого размера сделки и учитывают комиссию. Последующая цена или исход остаются только в измерении результата. Размер доступного в тот момент стакана здесь неизвестен; секундная метка ленты не определяет очерёдность внутри секунды.",
        "",
        "Первое условие — не менее $25 расчётной прибыли тейкеров за неделю на сделках, прошедших со старой ценой через 5–600 с. Второе — одно и то же правило R1 или R2 даёт положительную сумму в обеих половинах и положительную нижнюю границу 90%-го интервала общей суммы. Третье — у этого правила не менее десяти кластеров с исполнениями и не более 30% результата в крупнейшем кластере. Порог применяется к выборке с ограничением до 4 000 последних строк рынка.",
        "",
        "## Сравнение всех семейств",
        "",
        "В каждой паре первым указан замороженный отбор на десяти секундах, вторым — причинный на пяти. Денежные значения в таблице указаны в долларах за неделю на выбранных рынках. В предпоследнем столбце указаны правила, у которых одновременно выполнены условия 2 и 3.",
        "",
        "| Семейство | Рынков | События, 10 / 5 с | Прибыль тейкеров, 10 / 5 с | R1, 10 / 5 с | R2, 10 / 5 с | Правила 2+3, 10 / 5 с | Все условия, 10 / 5 с |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for family, row in data["families"].items():
        a, b = row["frozen"], row["causal"]

        def rpair(k):
            return (
                amount(a["rules"][k]["weekly_usd"])
                + " / "
                + amount(b["rules"][k]["weekly_usd"])
            )

        out.append(
            f"| {family} | {row['markets']} | {a['events']} / {b['events']} | {amount(a['stale_profit_after5s_weekly'])} / {amount(b['stale_profit_after5s_weekly'])} | {rpair('R1')} | {rpair('R2')} | {winners(a)} / {winners(b)} | {yes(a['passes'])} / {yes(b['passes'])} |"
        )
    out += [
        "",
        "## Разбивка причинного варианта по правилам",
        "",
        "Результаты половин и интервал даны в долларах за период. Доля крупнейшего кластера определена только при положительной общей сумме.",
        "",
        "| Семейство | Правило | Ранняя / поздняя сумма | 90% интервал общей суммы | Доля крупнейшего | Кластеров с исполнением | Условия 1 / 2 / 3 |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for family, row in data["families"].items():
        b = row["causal"]
        for r, c in b["rules"].items():
            lo, hi = c["ci90_total_usd"]
            top = (
                "—"
                if c["largest_cluster_share"] is None
                else f"{100 * c['largest_cluster_share']:.1f}%"
            )
            out.append(
                f"| {family} | {r} | {amount(c['early_usd'])} / {amount(c['late_usd'])} | [{amount(lo)}, {amount(hi)}] | {top} | {c['clusters_filled']} | {yes(b['condition_1'])} / {yes(c['condition_2'])} / {yes(c['condition_3'])} |"
            )
    out += [
        "",
        f"Расчёт с {data['started_utc']} по {data['completed_utc']}. Исходный алгоритм закреплён в `{data['estimator_commit']}`. Команда воспроизведения из корня клона — `latency/.venv/bin/python -m latency.tape_sweep.causal --rank {data['r_eff']}`. SHA-256 агрегированного JSON — `{digest}`.",
    ]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rank", choices=(114, 150), type=int, required=True)
    run(parser.parse_args().rank)
