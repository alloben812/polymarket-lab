"""Run the pinned independent tape estimator against the registered Mac sample, offline."""

from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "latency/data/tape_sweep"
REV = "97e1b3f060fa8d83dfe0f8fbb22dfd90efc10dd8"
SCRIPT = "studies/gaps/exchange_sweep_tapes/audit/a1_recompute.py"
AUDIT_SHA = "f594a2bbba545a8036f2a32019947dfc09ee1030988746f6ad52eb278cc3e543"
REFERENCE = "06f3da15490a541b94e2fc3dd202c5e416e4bfc9"
WEEKS = 90 / 7


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_file(rev, path):
    return subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)


def select(rows):
    rows = {row["family"]: row["stale_profit_after5s"] for row in rows}
    if len(rows) != 82:
        raise ValueError("expected the 82 registered families")
    top = sorted(rows, key=lambda f: (-rows[f], f))[:5]
    by_hash = sorted(
        set(rows) - set(top), key=lambda f: (hashlib.sha1(f.encode()).hexdigest(), f)
    )
    return top + by_hash[:5]


def plain_rows(compact):
    # The audit needs side and relative outcome labels. It never uses the taker identity.
    out = []
    for stamp, buy, outcome, price, size, _ in compact:
        if buy not in (0, 1) or outcome not in (0, 1):
            raise ValueError("invalid side or outcome")
        out.append(
            {
                "t": stamp,
                "side": "BUY" if buy else "SELL",
                "o": str(outcome),
                "p": price,
                "z": size,
            }
        )
    return out


def stage(db, sample, families, dest):
    listing = dest / "gaps_calibration_map/listing"
    listing.mkdir(parents=True)
    tapes = dest / "tapes"
    tapes.mkdir()
    markets = [m for m in sample if m["fam"] in families]
    if len(markets) != 1500 or len({m["cid"] for m in markets}) != len(markets):
        raise ValueError("expected 1500 different markets")
    for fam in families:
        if sorted(m["rank"] for m in markets if m["fam"] == fam) != list(range(1, 151)):
            raise ValueError("rank coverage mismatch")
    manifest = hashlib.sha256()
    with (
        gzip.open(listing / "markets.jsonl.gz", "wt") as meta,
        (dest / "status.jsonl").open("w") as status,
    ):
        for m in sorted(markets, key=lambda m: (m["fam"], m["rank"])):
            cid = m["cid"]
            family, rank, done, cursor, total = db.execute(
                "SELECT family,rank,done,cursor,n FROM markets WHERE cid=?", (cid,)
            ).fetchone()
            if (family, rank, done) != (m["fam"], m["rank"], 1) or cursor:
                raise ValueError("unsealed market or wrong rank")
            compact = []
            pages = []
            for page, blob in db.execute(
                "SELECT page,data FROM pages WHERE cid=? AND data IS NOT NULL ORDER BY page",
                (cid,),
            ):
                pages.append((page, sha(blob)))
                compact.extend(json.loads(gzip.decompress(blob)))
            if len(compact) != min(total, 4000) or any(
                a[0] < b[0] for a, b in zip(compact, compact[1:])
            ):
                raise ValueError("invalid registered prefix")
            if (m["closed"][:10] < "2026-10-16") != (m["part"] == "early"):
                raise ValueError("registered half mismatch")
            meta.write(
                json.dumps(dict(m, closedTime=m["closed"], outcomes=["0", "1"])) + "\n"
            )
            status.write(
                json.dumps(
                    {"cid": cid, "fam": family, "src": "tapes", "rows": len(compact)}
                )
                + "\n"
            )
            # Preserve the API order within each second for the independent parser.
            (tapes / (cid + ".json")).write_text(
                json.dumps(plain_rows(compact), separators=(",", ":"))
            )
            manifest.update(
                (
                    json.dumps(
                        [family, rank, cid, len(compact), pages], separators=(",", ":")
                    )
                    + "\n"
                ).encode()
            )
    return manifest.hexdigest()


def compare(reference, audit):
    metrics = audit["protocol"]

    def numbers(main, other, precision=None):
        match = main == other if precision is None else round(main, precision) == other
        return {
            "registered": main,
            "independent": other,
            "difference": round(other - main, 6),
            "matches_printed_precision": match,
        }

    r1 = reference["sims"]["R1|5|50|1"]
    return {
        "events": numbers(reference["events"], metrics["events"]),
        "confirmed": numbers(reference["confirmed"], metrics["confirmed"]),
        "reverted": numbers(
            reference["reverted"], metrics["events"] - metrics["confirmed"]
        ),
        "profit_after5_total": numbers(
            reference["stale_profit_after5s"], metrics["stale_5plus"], 0
        ),
        "profit_after5_weekly": numbers(
            reference["stale_profit_after5s_per_week"],
            metrics["stale_5plus_per_week"],
            1,
        ),
        "r1_weekly": numbers(r1["per_week"], metrics["R1_5_50_per_week"], 2),
        "r1_early_total": numbers(r1["early"], metrics["R1_5_early_late"][0], 1),
        "r1_late_total": numbers(r1["late"], metrics["R1_5_early_late"][1], 1),
    }


def diagnostic(db, sample, script, families):
    """Attribute differences in a separate counterfactual; never change the primary audit."""
    import types

    # These functions were inspected, are pinned by SHA and contain no top-level workflow.
    # The parser and events retain the independent arithmetic in both diagnostic variants.
    subset = script.decode().split("def main():")[0]
    first = "DATA, STATUS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]"
    guard = "if t - 300 < tfirst: i += 1; continue"
    if subset.count(first) != 1 or subset.count(guard) != 1:
        raise ValueError("unexpected audit source")
    subset = subset.replace(first, "DATA = STATUS = OUT = None")
    original = {}
    corrected = {}
    exec(compile(subset, "<pinned a1 functions>", "exec"), original)
    corrected_subset = subset.replace(
        guard, "if m['truncated'] and t - 300 < tfirst: i += 1; continue"
    )
    exec(compile(corrected_subset, "<counterfactual a1 functions>", "exec"), corrected)

    auth = {}
    with gzip.open(DATA / "analysis/events.jsonl.gz", "rt") as events:
        for line in events:
            event = json.loads(line)
            if event["fam"] in families:
                auth[event["cid"], event["t0"]] = event
    out = {}
    for fam in families:
        subset_markets = [m for m in sample if m["fam"] == fam]
        modeled_delay = {e["ld"] for e in auth.values() if e["fam"] == fam}
        if len(modeled_delay) != 1:
            raise ValueError("ambiguous registered family latency")
        delay = modeled_delay.pop()
        # One intervention per family. BTC/culture have equal latency; CFB/MLB change only latency.
        use_guard = fam in ("crypto-updown-5m-btc", "culture-other")
        adjusted = corrected if use_guard else dict(original)
        if not use_guard:
            adjusted["events"] = types.FunctionType(
                original["events"].__code__,
                adjusted,
                argdefs=original["events"].__defaults__,
            )
            adjusted["delay_of"] = lambda family: delay
        by_key = {}
        recalculated = []
        removed_from_primary = []
        for m in subset_markets:
            cid = m["cid"]
            (total,) = db.execute(
                "SELECT n FROM markets WHERE cid=?", (cid,)
            ).fetchone()
            tape = []
            for (blob,) in db.execute(
                "SELECT data FROM pages WHERE cid=? AND data IS NOT NULL ORDER BY page",
                (cid,),
            ):
                tape.extend(json.loads(gzip.decompress(blob)))
            m = dict(m, truncated=total > 4000, outcomes=["0", "1"])
            rows = original["parse"](plain_rows(tape), m)
            for e in original["events"](rows, m, fam):
                by_key[(cid, e["t0"])] = e["conf"]
            recalculated.extend(adjusted["events"](rows, m, fam))
            for k, ev in [
                (k, ev) for k, ev in auth.items() if k[0] == cid and k not in by_key
            ]:
                removed_from_primary.append(
                    {
                        "slug": m["slug"],
                        "t0": ev["t0"],
                        "seconds_since_first_retained_trade": ev["t0"] - rows[0][0],
                        "truncated": m["truncated"],
                        "confirmed": ev["conf"],
                        "registered_profit_after5": round(
                            sum(ev.get("stale_prof", [])[3:]), 2
                        ),
                    }
                )
        check_keys = {(e["cid"], e["t0"]): e["conf"] for e in recalculated}
        reg_keys = {key: e["conf"] for key, e in auth.items() if e["fam"] == fam}
        out[fam] = {
            "single_intervention": "require 300s from first print only if tape was truncated"
            if use_guard
            else "use registered one-second taker delay",
            "registered_taker_delay_s": delay,
            "pinned_audit_taker_delay_s": original["delay_of"](fam),
            "registered_events_absent_from_original_audit": removed_from_primary,
            "original_audit_events_absent_from_registered": len(
                set(by_key) - set(reg_keys)
            ),
            "counterfactual_all_event_ids_and_classifications_match": check_keys
            == reg_keys,
            "counterfactual_confirmed_profit_after5_per_week": round(
                sum(e["stale"].get("5+", 0) for e in recalculated if e["conf"]) / WEEKS,
                2,
            ),
            "counterfactual_r1_per_week": round(
                sum(e.get("R1_5", 0) for e in recalculated) / WEEKS, 2
            ),
        }
    return out


def markdown(result):
    families = result["results"]
    all_match = sum(
        all(m["matches_printed_precision"] for m in r["metrics"].values())
        for r in families.values()
    )
    rows = sum(r["rows"] for r in families.values())
    n_trades = format(rows, ",").replace(",", " ")
    lines = [
        "# Независимый пересчёт десяти семейств",
        "",
        f"Проверено {n_trades} сделок в 1 500 рынках. По всем показателям на точности независимого отчёта совпали {all_match} из 10 семейств. У BTC 5 минут и culture-other разошлось число событий, у американского студенческого футбола и MLB — результат R1.",
        "",
        "За 90 дней проверены ранги 1–150 всех десяти семейств. Использованы последние 4 000 строк каждого рынка, как в опубликованной таблице. Пять семейств выбраны по сумме прибыли покупателей после пятой секунды за всю выборку. Ещё пять получили наименьший SHA-1 от имени среди остальных семейств. Для первой проверки запущен исходный a1_recompute.py без правок, его вывод сравнивается ниже.",
        "",
        "В каждой ячейке сначала указан зарегистрированный расчёт, затем независимый. Денежные результаты выражены в долларах за неделю выборки. Прибыль покупателей учитывает только удержавшиеся скачки и последующую цену. R1 моделирует заявку 50 долларов с задержкой 5 секунд и лимитом в половину объёма сделки. Оба расчёта допускают подтверждение скачка до десятой секунды.",
        "",
        "| Семейство | События | Удержались | Развернулись | Прибыль покупателей после 5 с, $/нед. | R1, $/нед. |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for fam, r in result["results"].items():
        cells = []
        for key in (
            "events",
            "confirmed",
            "reverted",
            "profit_after5_weekly",
            "r1_weekly",
        ):
            m = r["metrics"][key]
            cells.append(f"{m['registered']} / {m['independent']}")
        lines.append("| " + " | ".join([fam, *cells]) + " |")
    lines += [
        "",
        "## Что вызвало расхождения",
        "",
        "В отдельной проверке для BTC 5 минут и culture-other изменено только одно условие. Исходный проверяющий требует 300 секунд от первой сделки для каждого рынка. Основной расчёт требует это только для лент, обрезанных на границе 4 000 строк. Для CFB и MLB в проверке изменена только задержка исполнения. Зарегистрированный расчёт добавляет одну секунду, независимый по этим семействам — ноль.",
        "",
        "| Семейство | События и метки после замены условия | Прибыль после 5 с, $/нед. | R1, $/нед. |",
        "|---|---|---:|---:|",
    ]
    for fam, diag in result["diagnostics"].items():
        same = (
            "совпали"
            if diag["counterfactual_all_event_ids_and_classifications_match"]
            else "остались расхождения"
        )
        lines.append(
            f"| {fam} | {same} | {diag['counterfactual_confirmed_profit_after5_per_week']} | {diag['counterfactual_r1_per_week']} |"
        )
    lines += [
        "",
        "Проверяющий печатает сумму прибыли за весь период в целых долларах, недельную прибыль покупателей до десятых, недельный R1 до сотых. Основной код округляет денежный результат на уровне события и временного интервала. В signal_audit.json приведены обе исходные точности, разницы и сверка половин R1. Для расхождений по событиям приведены время от первой сделки, признак обрезания и публичный slug.",
        "",
        "Запуск из корня проекта:",
        "",
        "```sh",
        "latency/.venv/bin/python -m latency.tape_sweep.signal_audit",
        "```",
        "",
        f"Верификатор взят из коммита {REV}, SHA-256 {AUDIT_SHA}. Ориентир families.json закреплён коммитом {REFERENCE}. Обе программы получили одни и те же сделки, собранные на Mac. Реконструкция полей использовала сохранённые сторону, индекс исхода, цену, размер и время. Сетевая доставка исходных сделок второй раз не проверялась.",
    ]
    return "\n".join(lines) + "\n"


def run():
    frozen = git_file(REV, SCRIPT)
    if sha(frozen) != AUDIT_SHA:
        raise ValueError("audit source hash mismatch")
    primary = git_file(REFERENCE, "latency/tape_sweep/families.json")
    if sha(primary) != sha((HERE / "families.json").read_bytes()):
        raise ValueError("published reference changed")
    rows = json.loads(primary)
    families = select(rows)
    print("independent audit: preparing 1500 markets", *families, flush=True)
    sample_path = DATA / "original_sample.json.gz"
    sample = json.loads(gzip.decompress(sample_path.read_bytes()))
    db = sqlite3.connect((DATA / "state.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        with tempfile.TemporaryDirectory(dir=DATA, prefix="signal-audit-") as temp:
            root = Path(temp)
            digest = stage(db, sample, families, root)
            script = root / "a1_recompute.py"
            script.write_bytes(frozen)
            print("audit staged; running the pinned script", flush=True)
            subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(script),
                    str(root),
                    str(root / "status.jsonl"),
                    str(root / "out.json"),
                    *families,
                ],
                check=True,
                stdout=sys.stdout,
            )
            raw = json.loads((root / "out.json").read_bytes())
        print(
            "primary audit complete; checking discrepant event IDs and latency",
            flush=True,
        )
        causes = diagnostic(
            db,
            sample,
            frozen,
            ["crypto-updown-5m-btc", "culture-other", "cfb-ml", "mlb-ml"],
        )
    finally:
        db.close()
    registered = {r["family"]: r for r in rows}
    results = {}
    for fam in families:
        r = raw[fam]
        if r["row_count_mismatch_vs_author"] or r["rows"] != registered[fam]["rows"]:
            raise ValueError("row coverage differs for " + fam)
        results[fam] = {
            "verified_nonempty_markets": r["markets"],
            "registered_markets": registered[fam]["markets"],
            "rows": r["rows"],
            "metrics": compare(registered[fam], r),
        }
    result = {
        "audit_revision": REV,
        "audit_path": SCRIPT,
        "audit_sha256": AUDIT_SHA,
        "reference_revision": REFERENCE,
        "reference_sha256": sha(primary),
        "sample_sha256": sha(sample_path.read_bytes()),
        "selected_pages_manifest_sha256": digest,
        "audit_output_sha256": sha(
            json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()
        ),
        "scope": "150 ranks per family, newest 4000 API rows per market, registered 10s confirmation, 90/7 weeks",
        "selection": {
            "highest_profit_after5": families[:5],
            "lowest_sha1_from_remaining": families[5:],
        },
        "results": results,
        "diagnostics": causes,
    }
    (HERE / "signal_audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    (HERE / "signal_audit.md").write_text(markdown(result))
    return result


if __name__ == "__main__":
    run()
