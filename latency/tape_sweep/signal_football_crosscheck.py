"""Cross-reference the published football book tables with the locally sealed tape table."""

import csv
import gzip
import hashlib
import io
import json
import re
import subprocess
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLOUD = "8f76ae9929eb944713bcbe8152be254485fe175d"
MAC = "b1bf5fdaed2eb1f40f76c17b84643bc9aa55d879"
BASE = "studies/gaps/soccer_follow_books/"
FAMILIES = ("soccer-top-ml", "soccer-other-ml")
DELAYS = (5, 15, 30, 60, 120)
SIZES = (50, 500, 5000)
BUYERS = {"B0": "B0", "S1": "C1", "S2": "C2"}


def source(rev, path):
    return subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)


def cloud_report(raw):
    rows = {}
    group = None
    for line in raw.decode().splitlines():
        if line.startswith("## Tables, IN-SAMPLE"):
            break
        if line.startswith("### out: buyer"):
            group = next(b for b in BUYERS if f"buyer {b} " in line)
        if not group or not line.startswith("|"):
            continue
        col = [x.strip() for x in line.strip("|").split("|")]
        if col[0] not in (*FAMILIES, "pooled"):
            continue
        f, d, b = col[:3]
        k = (f, group, int(d), int(b))
        if k in rows:
            raise ValueError("duplicate book row")
        nums = [int(x.replace(",", "")) for x in col[3:7]]

        def val(i):
            return dict(
                roi=float(col[i]), week=int(col[i + 1].split()[0].replace(",", ""))
            )

        rows[k] = dict(zip(["eligible", "filled", "sent_usd", "filled_usd"], nums))
        if group == "S2":
            rows[k]["settlement"] = val(10)
        else:
            rows[k].update(P10=val(10), settlement=val(13))
    if set(rows) != set(product([*FAMILIES, "pooled"], BUYERS, DELAYS, SIZES)):
        raise ValueError("incomplete book grid")
    return rows


def check_audit(books, pooled, by_family):
    checked = 0
    for cell, marks in pooled["table"].items():
        b, d, size = cell.split()
        r = books["pooled", b, int(d[1:]), int(size)]
        for mark, values in marks.items():
            if mark not in ("exit", "hold") or (b == "S2" and mark == "exit"):
                continue
            report = r[{"exit": "P10", "hold": "settlement"}[mark]]
            if (
                r["eligible"] != values["tried"]
                or r["filled"] != values["filled"]
                or abs(report["roi"] - values["per_usd"]) > 0.000551
                or abs(report["week"] - values["week"]) > 1.01
            ):
                raise ValueError("independent book aggregation differs: " + cell)
            checked += 1
    family_cells = 0
    for k, vs in by_family.items():
        m = re.fullmatch(
            r"(B0|S1|S2) d(\d+) (soccer-(?:top|other)-ml) result_(hold|exit)", k
        )
        if not m:
            continue
        b, d, f, mark = m.groups()
        for s, v in zip(SIZES, json.loads(vs), strict=True):
            report = books[f, b, int(d), s][
                {"exit": "P10", "hold": "settlement"}[mark]
            ]["week"]
            if abs(report - v) > 1:
                raise ValueError("independent family aggregation differs")
            family_cells += 1
    return checked, family_cells


def generate():
    cloud = source(CLOUD, BASE + "addendum_1_results.md")
    audit = source(CLOUD, BASE + "audit_addendum_1.md")
    book = cloud_report(cloud)
    a = json.loads(source(CLOUD, BASE + "audit_add1/agg_out.json"))
    af = json.loads(source(CLOUD, BASE + "audit_add1/fam_out.json"))
    confirmations = check_audit(book, a, af)
    tape_bytes = source(MAC, "latency/tape_sweep/signal_prize_table.jsonl.gz")
    manifest = json.loads(source(MAC, "latency/tape_sweep/signal_prize_manifest.json"))
    tape_sha = hashlib.sha256(tape_bytes).hexdigest()
    if manifest["sha256"]["signal_prize_table.jsonl.gz"] != tape_sha:
        raise ValueError("tape seal mismatch")
    tape = {}
    for line in gzip.decompress(tape_bytes).splitlines():
        r = json.loads(line)
        if r["family"] in FAMILIES and r["part"] == "all":
            key = (r["family"], r["buyer"], r["delay_s"], r["budget_usd"], r["mark"])
            if key in tape:
                raise ValueError("duplicate tape row")
            tape[key] = r
    data = []
    for f, b, d, size in product([*FAMILIES, "pooled"], BUYERS, DELAYS, SIZES):
        books = book[f, b, d, size]
        for mark in ("settlement",) if b == "S2" else ("settlement", "P10"):
            group = [
                tape[g, BUYERS[b], d, size, mark]
                for g in FAMILIES
                if f in ("pooled", g)
            ]

            def total(key):
                return sum(x[key] for x in group)

            spent = total("valued_capital_usd")
            data.append(
                dict(
                    family=f,
                    buyer=b,
                    delay_s=d,
                    budget_usd=size,
                    comparison="same_settlement"
                    if mark == "settlement"
                    else "different_valuations",
                    tape_mark=mark,
                    book_mark="V_hold" if mark == "settlement" else "V_exit10",
                    tape_events=total("causal_events"),
                    book_events=book[f, "B0", d, size]["eligible"],
                    tape_orders=total("eligible"),
                    book_orders=books["eligible"],
                    tape_fills=total("filled"),
                    book_fills=books["filled"],
                    tape_usd_filled=round(total("capital_filled_usd"), 6),
                    tape_usd_valued=round(spent, 6),
                    book_usd_filled=books["filled_usd"],
                    tape_capacity=round(
                        total("capital_filled_usd") / (size * total("eligible")), 6
                    ),
                    book_capacity=round(books["filled_usd"] / books["sent_usd"], 6),
                    tape_roi=round(total("profit_usd") / spent, 6) if spent else None,
                    book_roi=books[mark]["roi"],
                )
            )
    if len(data) != 225:
        raise ValueError("grid has missing scenarios")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    (HERE / "signal_football_crosscheck.csv").write_text(out.getvalue())
    notes = [
        "# Футбольные исходы матчей. Ленты и архивные стаканы",
        "",
        "На заявке $50 с задержкой 5 секунд ожидаемая сторона удержавшегося скачка при оценке по исходу дала в ведущих лигах +10,35% на лентах и −9,1% на стаканах, в остальных лигах −2,36% и +14,9%. Положительное среднее по двум лигам скрывает смену знака в каждой из них.",
        "",
        "Взяты только soccer-top-ml и soccer-other-ml. По лентам это 142 и 170 причинных скачков среди 150 крупнейших рынков каждого семейства за 90 дней. По стаканам — 113 и 406 скачков в других матчах, у которых ни один рынок не попал в эту выборку. Обработано 79 часов, в 73 из них были события. Ещё 49 событий в общих матчах стаканного отчёта не входят в сверку.",
        "",
        "Во всех ячейках доходность — прибыль после комиссии в процентах от фактически исполненных долларов с известной оценкой. Для объединения лиг в лентах делятся суммы прибыли и капитала. Для стаканов взята опубликованная строка pooled. Ёмкость — доля исполненных долларов от суммы всех отправленных заявок данного покупателя, включая неисполненные. Объём не взвешивается по обороту всего семейства.",
        "",
        "## Одинаковая оценка по официальному исходу",
        "",
        "Задержка 5 секунд после начала скачка плюс задержка сопоставления. В каждой ячейке указаны проценты для ленты / стакана. Б0 покупает направление каждого скачка. С1 знает, что движение удержится. С2 знает официальный исход.",
        "",
        "| Покупатель | $50 | $500 | $5 000 |",
        "|---|---:|---:|---:|",
    ]

    def table(b, mark, field, family="pooled", separator=", "):
        q = [
            next(
                r
                for r in data
                if (
                    r["family"],
                    r["buyer"],
                    r["delay_s"],
                    r["budget_usd"],
                    r["tape_mark"],
                )
                == (family, b, 5, s, mark)
            )
            for s in SIZES
        ]
        return separator.join(
            f"{r['tape_' + field] * 100:.2f} / {r['book_' + field] * 100:.2f}"
            for r in q
        )

    notes += [
        f"| {label} | {table(b, 'settlement', 'roi', separator=' | ')} |"
        for b, label in zip(BUYERS, ("Б0", "С1", "С2"))
    ]
    notes += [
        "",
        f"Ёмкость Б0 при той же задержке для трёх сумм, лента / стакан, %: {table('B0', 'settlement', 'capacity')}. В книге 519 попыток и 510 непустых покупок при $50, у ленты 312 попыток. Исполнение в стакане определяется показанной глубиной в момент прихода, в ленте — половиной объёма подходящих принтов за следующие 30 секунд. Ограничение цены в книге — лучший ask плюс 0,02, у С2 также максимум 0,97. Для ленты потолок берётся от первого подходящего принта плюс 0,02. Обе модели удержания платят входную тейкерскую комиссию r·p·(1−p) на акцию.",
        "",
        "По каждой лиге отдельно, С1 с оценкой по исходу и задержкой в 5 секунд:",
        "",
        "| Семейство | $50 | $500 | $5 000 |",
        "|---|---:|---:|---:|",
        *[f"| {f} | {table('S1', 'settlement', 'roi', f, ' | ')} |" for f in FAMILIES],
        "",
        "Источник времени у лент — целые секунды сделок, у стаканов — метки получения сообщений архиватором. Ленты добавляют футбольную задержку сопоставления в одну секунду, стаканы берут secondsDelay рынка (одну секунду при отсутствии значения) и проверяют, что в предыдущую минуту поступали обновления.",
        "",
        "## Оценки через 600 секунд различаются",
        "",
        f"Для С1 при 5 секундах лента по последующей цене и стакан при продаже дают соответственно, в процентах: {table('S1', 'P10', 'roi')}. P10 ленты — ориентир по состоявшимся сделкам, с запасным правилом при редких принтах. Продажа в стакане проходит по доступным bid с выходной комиссией, остаток оценивается по исходу. Поэтому вычитать эти оценки как чистую стоимость исполнения нельзя. С1 также использует разные признаки сохранения движения: наблюдаемые цены ленты и середину квалифицированного стакана. Если требуемой цены в конце окна нет, лента оставляет статус неизвестным. Стаканный отчёт при отсутствии середины включает событие в число неудержавшихся, если к тому моменту нет подходящего разрешения исхода.",
        "",
        "**Доверительные интервалы и точность сигнала.** Ленты используют 90%-е интервалы по кластерам событий, стаканы — 95%-е по матчам без учёта неопределённости отбора часов. Недельная оценка стаканов масштабирует 79 часов до 1 218, ленты делят 90-дневный результат на 90/7 недель. Эти недельные суммы не сопоставлялись. Порог точности лент основан на прибыли на событие, включая пустые исполнения. В стаканном отчёте он основан на прибыли на исполненный доллар. Для отрицательных задержек у лент вообще нет наблюдения: опубликованная проверка четырёх часов и 21 события до первого принта не воспроизводилась.",
        "",
        "**Предел вывода.** При 5 секундах на обоих наборах данных С1 при удержании к исходу даёт положительную доходность на $50 и отрицательную на $5 000. Это гипотетический покупатель, которому заранее известно последующее поведение цены. Насколько рано работал реальный источник, эти числа не измеряют.",
        "",
        "## Как проверить",
        "",
        "Файл signal_football_crosscheck.csv содержит 135 строк с одинаковой оценкой по исходу и 90 строк с явно разными оценками в 600 секунд. Включены каждая лига и их объединение, 5 задержек и 3 размера заявки. Столбцы содержат число событий, отправленных и исполненных заявок, капитал и доходность.",
        "",
        f"Расчёт Mac закреплён в {MAC}, SHA-256 таблицы {tape_sha}. Результат стаканов и аудит взяты из {CLOUD}, каталог studies/gaps/soccer_follow_books. SHA-256 addendum_1_results.md {hashlib.sha256(cloud).hexdigest()}, audit_addendum_1.md {hashlib.sha256(audit).hexdigest()}. В независимом отчёте HOLDS построчно сопоставлены 330 заявок за четыре отдельных часа. На Mac проверены {confirmations[0]} агрегатов аудитора для двух лиг вместе и {confirmations[1]} опубликованных ячеек по отдельным лигам на точности представления. Это сверка опубликованных таблиц. Архивные стаканы на Mac заново не воспроизводились.",
        "",
        "```sh",
        "latency/.venv/bin/python -m latency.tape_sweep.signal_football_crosscheck",
        "```",
        "",
    ]
    (HERE / "signal_football_crosscheck.md").write_text("\n".join(notes))
    return data, confirmations


if __name__ == "__main__":
    data, checks = generate()
    print(
        f"{len(data)} matched configurations; {checks[0]} pooled + {checks[1]} family published audit cells checked"
    )
