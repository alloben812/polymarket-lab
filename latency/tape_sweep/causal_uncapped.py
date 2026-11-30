"""Offline post-hoc +5s eligibility on the identical sealed full rank-150 tapes."""

from collections import Counter, defaultdict

import fcntl
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from . import causal, fetch, finalize, full_store, uncapped

BASELINE_SHA = "acf7da04ebf27a468c3f1a8691347653321699ca98cd6ae946bddd67dd3eed1e"
OUTPUT = "causal_uncapped_r150"


def estimator_rows(path):
    # The frozen s3 reverses the stable export before sorting on seconds again.
    # Hash uncompressed bytes: gzip recording timestamps vary between invocations.
    with gzip.open(path, "rb") as stream:
        payload = stream.read()
    rows = json.loads(payload)
    rows.reverse()
    rows.sort(key=lambda r: r[0])
    return rows, sha256(payload).hexdigest()


def events(db, sample, tapes, target, engine, status):
    tapes.mkdir()
    counts = defaultdict(Counter)
    roots = sha256()
    count = 0
    with (
        (tapes / "status.jsonl").open("w") as st,
        gzip.open(target, "wt", compresslevel=1) as dst,
    ):
        for i, m in enumerate(sample, 1):
            uncapped.protected()
            cid = m["cid"]
            meta = db.execute(
                "SELECT n, total_usd, done, cursor FROM markets WHERE cid=?", (cid,)
            ).fetchone()
            if meta is None or not meta["done"] or meta["cursor"]:
                raise ValueError("unsealed tape in cohort")
            rec, quantities = uncapped.export_market(
                m, full_store.market_pages(db, cid), meta["n"], meta["total_usd"], tapes
            )
            counts[m["fam"]].update(quantities)
            path = tapes / (cid + ".jsonl.gz")
            ordered, digest = estimator_rows(path)
            roots.update((cid + " " + digest + "\n").encode("ascii"))
            path.unlink()
            st.write(json.dumps(rec) + "\n")
            for e in engine.market_events(m, ordered, False):
                dst.write(json.dumps(e, separators=(",", ":")) + "\n")
                count += 1
            if i % 250 == 0:
                status("events", completed=i, markets=len(sample), events=count)
    return count, roots.hexdigest(), counts


def source_checks(full, counts, result):
    families = {r["family"]: r["frozen_metrics_full"] for r in full["families"]}
    if (
        full["r_eff"] != result["r_eff"]
        or result["markets_failed"]
        or result["families"] != 82
        or full["markets"] != result["markets_used"]
        or result["rows"] != full["coverage"]["rows"]
        or set(counts) != set(families)
    ):
        raise ValueError("full/causal cohort mismatch")
    for entry in full["families"]:
        old = entry["coverage"]
        new = counts[entry["family"]]
        if any(
            not math.isclose(old[k], new[k], rel_tol=1e-12, abs_tol=1e-5)
            for k in uncapped.FIELDS
        ):
            raise ValueError("family full-tape coverage mismatch")
    return families


def markdown(data, digest):
    def names(values):
        return ", ".join(values) or "ни одного"

    def fmt(value):
        return f"{value:+.2f}".replace(".", ",")

    def count(value):
        return f"{value:,}".replace(",", "\u202f")

    def passing(rule, variant):
        return variant["condition_1"] and rule["condition_2"] and rule["condition_3"]

    def ci(rule):
        lo, hi = rule["ci90_total_usd"]
        return f"[{fmt(lo)}, {fmt(hi)}]"

    frozen = data["frozen_candidates"]
    current = data["causal_candidates"]
    out = [
        "# C-8 · Полные ленты, решение к пятой секунде · не записано заранее",
        "",
        f"За 90 дней на {count(data['markets'])} рынках проверено {count(data['rows'])} строк. Число семейств, прошедших три условия при подтверждении к +10 с, — {len(frozen)} из 82 ({names(frozen)}). При подтверждении к +5 с — {len(current)} из 82 ({names(current)}). Число событий соответственно {count(data['frozen_events'])} и {count(data['causal_events'])}.",
        "",
        "Обе колонки используют полные ленты. Первоначальный зарегистрированный расчёт ограничивал рынок 4 000 последними строками и дал 0/82. Здесь отобраны те же 150 рынков на семейство, применены те же комиссии и тот же порядок сделок внутри секунды, включая границы страниц. Дополнительная проверка на том же периоде показывает чувствительность исторического результата. Реальный доступный стакан в этом архиве сделок не измерен.",
        "",
        "## Что изменилось у soccer-top-ml",
        "",
        "Доллары показаны после модельной комиссии на выбранных рынках. Каждая половина длится 45 дней. Интервал охватывает общую сумму за 90 дней и рассчитан бутстрэпом по кластерам. Модель ограничивает исполнение половиной наблюдаемого размера сделки при бюджете $50.",
        "",
        "| Подтверждение | Правило | За неделю, $ | За период, $ | Ранняя / поздняя половина, $ | 90% интервал суммы, $ | Доля крупнейшего кластера | Исполнений / кластеров с исполнением | Все три условия |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label, key in (("к +10 с", "frozen"), ("к +5 с", "causal")):
        variant = data["families"]["soccer-top-ml"][key]
        for rule, c in variant["rules"].items():
            share = c["largest_cluster_share"]
            frac = "—" if share is None else f"{share:.1%}".replace(".", ",")
            verdict = "да" if passing(c, variant) else "нет"
            out.append(
                f"| {label} | {rule} | {fmt(c['weekly_usd'])} | {fmt(c['total_usd'])} | {fmt(c['early_usd'])} / {fmt(c['late_usd'])} | {ci(c)} | {frac} | {c['orders_filled']} / {c['clusters_filled']} | {verdict} |"
            )
    out.extend(
        [
            "",
            "## Сравнение 82 семейств",
            "",
            "В каждой паре сначала дан результат с подтверждением за 10 секунд, затем за 5 секунд. Доход R1 и R2 указан за неделю по выборке, после комиссии. Первое условие требует не менее $25 в неделю расчётной прибыли тейкеров на запоздалых сделках. Второе требует положительного результата в обеих половинах и положительной нижней границы интервала. Третье требует не менее десяти кластеров с исполнением и не более 30% результата из одного кластера. Условия 2 и 3 должно пройти одно и то же правило.",
            "",
            "| Семейство | События | Прибыль тейкеров, $/нед. | R1, $/нед. | R2, $/нед. | Прошли все условия, 10 с / 5 с |",
            "|---|---:|---:|---:|---:|---|",
        ]
    )
    for name, pair in data["families"].items():
        a, b = pair["frozen"], pair["causal"]
        cols = [
            f"{a['events']} / {b['events']}",
            fmt(a["stale_profit_after5s_weekly"])
            + " / "
            + fmt(b["stale_profit_after5s_weekly"]),
        ]
        for r in causal.RULES:
            cols.append(
                fmt(a["rules"][r]["weekly_usd"])
                + " / "
                + fmt(b["rules"][r]["weekly_usd"])
            )
        verdict = [
            "+".join(r for r, c in variant["rules"].items() if passing(c, variant))
            or "—"
            for variant in (a, b)
        ]
        out.append(
            "| " + name + " | " + " | ".join(cols) + " | " + " / ".join(verdict) + " |"
        )
    out.extend(
        [
            "",
            "## Время решения и проверка исходных данных",
            "",
            "Начало события t₀ — первая сделка с отклонением не менее 0,03 от устойчивого предшествующего уровня. К t₀ + 5 c включительно требуется сделка с отклонением не менее 0,10 в выбранном направлении. Отклонённая попытка не запускает паузу на 600 секунд. Более поздняя сделка сама может стать новым t₀. Отбор событий и кластеризация повторены. Последующая цена используется при оценке результата. Секундные метки дают ограниченную точность для решения и исполнения.",
            "",
            f"Каждый полный экспорт прочитан из двух запечатанных баз, открытых в режиме чтения. Для каждого рынка проверены хеши страниц, число строк и оборот в долларах. Дополнительно по каждому семейству с полным расчётом сверены общее и восстановленное число строк, оборот и число рыночных лент. В [агрегированных результатах]({OUTPUT}.json) приведены R1 и R2 по всем семействам, исходные хеши, обе половины, интервалы и концентрация.",
            "",
            f"Закреплённый алгоритм `{data['estimator_commit']}`. SHA-256 списка хешей полных лент в порядке выборки `{data['sources']['full_tape_hash_list_sha256']}`. SHA-256 JSON результата `{digest}`.",
            "",
            f"Расчёт с {data['started_utc']} по {data['completed_utc']}. Команда воспроизведения из корня рабочего дерева — `latency/.venv/bin/python -m latency.tape_sweep.causal_uncapped`.",
            "",
        ]
    )
    return "\n".join(out)


def publish(data, tmp):
    body = (
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=1) + "\n"
    ).encode()
    hashes = {}
    for suffix, raw in (
        ("json", body),
        ("md", markdown(data, sha256(body).hexdigest()).encode()),
    ):
        name = OUTPUT + "." + suffix
        p = tmp / name
        p.write_bytes(raw)
        p.replace(fetch.HERE / name)
        hashes[name] = sha256(raw).hexdigest()
    return hashes


def run():
    os.umask(0o077)
    os.nice(15)
    for var in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[var] = "1"
    stage = fetch.DATA / "causal-uncapped-r150"
    stage.mkdir(exist_ok=True)

    def state(phase, **extra):
        fetch.atomic_json(
            stage / "status.json",
            dict(
                phase=phase,
                at=causal.utc(),
                pid=os.getpid()
                if phase in {"starting", "events", "statistics"}
                else None,
                **extra,
            ),
        )

    with (stage / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            state("starting")
            initial = causal.utc()
            baseline = fetch.HERE / "families_uncapped.json"
            if uncapped.sha_file(
                baseline
            ) != BASELINE_SHA or not uncapped.published_receipt(
                fetch.DATA / "analysis_uncapped"
            ):
                raise ValueError("invalid full-tape source fingerprint")
            full = finalize.loadfile(baseline)
            sample_path = fetch.DATA / "original_sample.json.gz"
            uni = fetch.DATA / "universe.json"
            sources = dict(
                full_report_sha256=BASELINE_SHA,
                sample_sha256=uncapped.sha_file(sample_path),
                universe_sha256=uncapped.sha_file(uni),
                frozen_scripts={},
            )
            if any(
                sources[k] != full["sources"][k]
                for k in ("sample_sha256", "universe_sha256")
            ):
                raise ValueError("source metadata changed")
            universe = finalize.loadfile(uni)
            sample = finalize.checked_metadata(
                fetch.sample(), finalize.loadfile(sample_path), universe
            )
            if finalize.disk_used() + 300_000_000 >= fetch.DISK_BUDGET:
                raise ValueError("insufficient scratch space")
            with TemporaryDirectory(dir=stage) as tmp:
                tmp = Path(tmp)
                out = tmp / "out"
                out.mkdir()
                src = tmp / "sample.json"
                fetch.atomic_json(src, sample)
                fetch.atomic_json(out / "universe.json", universe)
                s3, s4 = (tmp / k for k in finalize.SCRIPTS[:2])
                for script in (s3, s4):
                    code = fetch.blob(script.name)
                    digest = sha256(code).hexdigest()
                    if digest != full["sources"]["frozen_scripts"][script.name]:
                        raise ValueError("frozen estimator was changed")
                    sources["frozen_scripts"][script.name] = digest
                    script.write_bytes(code)
                with (
                    full_store.open_readonly() as db,
                    causal.estimator(s3) as eng,
                ):
                    full_store.require_complete(db)
                    n_events, root, counts = events(
                        db, sample, tmp / "tapes", tmp / "events.gz", eng, state
                    )
                sources["full_tape_hash_list_sha256"] = root
                state("statistics", completed=len(sample), events=n_events)
                finalize.frozen_call(
                    s4, (src, tmp / "tapes", tmp / "events.gz", out), stage
                )
                result = finalize.loadfile(out / "summary.json")
                if result["events"] != n_events:
                    raise ValueError("event count differs in aggregation")
                old = source_checks(full, counts, result)
                new = {r["family"]: r for r in finalize.loadfile(out / "families.json")}
                families = causal.compare(new, old)
                data = dict(
                    pre_registered=False,
                    r_eff=150,
                    estimator_commit=fetch.PIN,
                    delay_s=5,
                    budget_usd=50,
                    cap=None,
                    markets=len(sample),
                    rows=result["rows"],
                    started_utc=initial,
                    completed_utc=causal.utc(),
                    frozen_events=full["events"],
                    causal_events=n_events,
                    frozen_candidates=sorted(full["families_passing"]),
                    causal_candidates=sorted(result["families_passing"]),
                    sources=sources,
                    families=families,
                )
                hashes = publish(data, tmp)
                state(
                    "published",
                    rows=result["rows"],
                    markets=len(sample),
                    events=n_events,
                    candidates=data["causal_candidates"],
                    sha256=hashes,
                )
                print(
                    json.dumps(
                        {
                            "candidates": data["causal_candidates"],
                            "soccer": families["soccer-top-ml"],
                            "sha256": hashes,
                        }
                    ),
                    flush=True,
                )
        except BaseException as exc:
            state("error", reason=type(exc).__name__)
            raise


if __name__ == "__main__":
    run()
