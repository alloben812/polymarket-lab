# Отбор А и покрытие 855 рынков за четвёртые сутки

С 3 декабря 22:11 до 4 декабря 22:11 UTC зафиксированы все 1 440 решений А. Во всех указана причина `missing_recent_book`. Применённый список рынков пуст во всех минутах, свежих цен и полного списка наград для отбора не было. Какие рынки прошли бы правила при наблюдаемом стакане, неизвестно.

Первые 49 минут действовало решение от 3 декабря 22:00. Внутри суток были ещё 24 плановых отбора, от 3 декабря 23:00 до 4 декабря 22:00 включительно. Из них 23 действовали по 60 минут, последний — 11 минут. Каждый из 24 отмечен как неизмеримый. Число измеренных отборов, в которых все кандидаты отсеялись по правилам, равно нулю.

| Бумажная модель | Новых котировок / исполнений | Отборов с отказом из-за капитала / таких включений рынка | Свободно / связано на старте и в конце | Из связанного — стоимость долей | Рынков с перенесёнными долями / рынков с неопределённостью |
|---|---:|---:|---:|---:|---:|
| P | 0 / 0 | 0 / 0 | $10,80 / $189,20 | $169,20 | 13 / 1 |
| O | 0 / 0 | 0 / 0 | $7,00 / $193,00 | $160,60 | 14 / 2 |

У каждой модели свой лимит $200. На новых кандидатов капитал не распределялся. Журнал учёл все 1 440 минут, новых проводок не возникло. Из предыдущих суток P перенесла 190 долей YES и 130 NO, O — 190 YES и 150 NO. У P один рынок с неопределённостью без подтверждённых долей. У O таких рынков два, в одном из них подтверждены 20 долей NO. Для них нет текущей оценки по рынку. Нулевые счётчики подтверждают действия модели. Денежный результат открытых позиций неизвестен.

## Покрытие фиксированного списка

В списке 855 уникальных рынков. На момент его фиксации 30 ноября в 22:45 UTC их опубликованные ставки наград в сумме составляли $78 460 в сутки. Актуальные ставки, конкуренция, доли пула и возможная денежная выплата в рассматриваемые сутки неизвестны.

| Часть окна UTC, правая граница исключена | Минут | Возможных рынко-минут | Рынко-минут с первичным снимком |
|---|---:|---:|---:|
| 3 декабря 22:11–23:00 | 49 | 41 895 | 0 |
| 3 декабря 23:00 – 4 декабря 22:00 | 1 380 | 1 179 900 | 0 |
| 4 декабря 22:00–22:11 | 11 | 9 405 | 0 |
| Всего | 1 440 | 1 231 200 | 0 |

За каждую минуту есть квитанция о причине пропуска. В 1 420 минутах сработал лимит диска, что соответствует 1 214 100 рынко-минутам. Ещё 20 минут с 13:20 до 13:40 UTC 4 декабря отведены защите макроэкономического окна, это 17 100 рынко-минут. В каждой версии расчёта, к 30-й секунде и по полученной книге, отсутствуют одни и те же 1 231 200 наблюдений. Для нулевой конкуренции и обеих оценок доли нет ни одного измерения. У 23 полных внутренних часов числовые знаменатели равны нулю, а поля долей пусты. Обе неполные границы проверены по минутным квитанциям регистратора.

## Воспроизведение на Mac

Команда читает SQLite в одном снимке, почасовую таблицу и 1 440 первичных квитанций. Границы заданы целыми минутами UTC. SHA-256 текстового вывода `a629f5acef12b1039d0c57ab5c1e991049d2c94b155224b34c1fae0c83dd44a9`.

```sh
PYTHONDONTWRITEBYTECODE=1 latency/.venv/bin/python - <<'PY'
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import csv
import json

from latency.rewards.age_spread import read_only
from latency.rewards.quoter import HOME
from latency.rewards.quoter_store import unpack
from latency.rewards.selection_capital import report

root = HOME.parent
start, end = 29938931, 29940371
hours = range(start + (-start) % 60, end, 60)
with read_only(HOME / "paper.sqlite") as db:
    db.execute("BEGIN")
    ranked = report(db, start, end, campaign_start=29934611, variant="A")
    assert [x["minute"] for x in ranked["calendar_selections"]] == list(hours)
    for model, totals in ranked["models"].items():
        assert totals["hour_status_counts"] == {"missing_recent_book": 24}
        print(model, "hours, cash skips, market skips", totals["scheduled_hours"],
              totals["hours_with_cash_skips"], totals["market_selections_skipped_for_cash"])

    query = """SELECT d.minute, d.reason, d.payload, a.records, b.list_complete, b.totals
               FROM decisions d JOIN accounted a USING (minute) JOIN breadth b USING (minute)
               WHERE d.minute >= ? AND d.minute < ? ORDER BY d.minute"""
    reasons, ranks, events = Counter(), Counter(), Counter()
    ticks = []
    for tick, reason, payload, records, complete, breadth in db.execute(query, (start, end)):
        d = unpack(payload)
        ticks.append(tick)
        assert d["ranked_minute"] == tick // 60 * 60
        assert d["source_minute"] is None and d["list_complete"] is False
        assert d["roster"] == d["rows"] == [] and not complete and unpack(breadth) == {}
        reasons[reason] += 1
        ranks[d["ranked_minute"]] += 1
        events.update((r.get("model"), r["kind"]) for r in unpack(records))
    assert ticks == list(range(start, end))
    assert reasons == {"missing_recent_book": 1440}
    assert list(ranks.values()) == [49] + [60] * 23 + [11]
    print("minute reasons", dict(reasons), "ledger events", dict(events))

    for tick in (start - 1, end - 1):
        raw, = db.execute("SELECT audit FROM accounted WHERE minute=?", (tick,)).fetchone()
        for model, a in unpack(raw)["summary"].items():
            vals = [round(a[k], 2) for k in
                    ("paper_capital_limit_usd", "free_usd", "locked_usd", "inventory_cost_usd")]
            inventory = a["open_inventory"]
            quantities = [sum(x[k] for x in inventory) for k in ("yes_shares", "no_shares")]
            with_shares = sum(x["yes_shares"] + x["no_shares"] > 0 for x in inventory)
            print(tick, model, vals, with_shares, quantities, len(a["uncertain_markets"]),
                  a["inventory_mark_pnl_usd"])
pool = root / "hourly_pool_share"
cohort = json.loads((pool / "cohort.json").read_bytes())
ids = cohort["markets"]
assert sha256(("\n".join(sorted(ids)) + "\n").encode()).hexdigest() == cohort["ids_sha256"]
assert len(ids) == cohort["cohort_count"] == 855
print("anchor daily USD", sum(Decimal(str(m["rate"])) for m in ids.values()))
slot_reasons = Counter()
missing = []
for tick in range(start, end):
    slot = json.loads((root / "slots" / f"{tick}.json").read_bytes())
    assert slot["minute"] == tick and slot["complete"] is False and "both_books" not in slot
    assert not (root / "minutes" / f"{tick}.jsonl.zst").exists()
    slot_reasons[slot["reason"]] += 1
    if slot["reason"] == "protected_macro_window":
        missing.append(tick)
assert missing == list(range(29939840, 29939860))
assert slot_reasons == {"disk_guard": 1420, "protected_macro_window": 20}
print("book slots", dict(slot_reasons))
interior = {datetime.fromtimestamp(t * 60, UTC).strftime("%Y-%m-%dT%H:00Z")
            for t in hours if t + 60 <= end}
with (pool / "hourly.csv").open(newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["hour_utc"] in interior]
assert len(rows) == 46
for mode in ("by_30s", "observed"):
    part = [r for r in rows if r["mode"] == mode]
    assert len(part) == len(interior) == 23 and {r["hour_utc"] for r in part} == interior
    for r in part:
        assert r["window_state"] == "full_hour" and int(r["cohort_markets"]) == len(ids)
        assert int(r["market_minutes"]) == int(r["unrecorded_market_minutes"]) == 60 * len(ids)
        assert int(r["elapsed_minutes"]) == 60 and int(r["recorded_minutes"]) == 0
        for name in ("empty", "best", "half"):
            assert int(r[name + "_n"]) == 0 and Decimal(r[name + "_rate_denominator"]) == 0
            assert r[name + "_share"] == r[name + "_rate_weighted"] == ""
    groups = (49 * len(ids), sum(int(r["unrecorded_market_minutes"]) for r in part),
              11 * len(ids))
    print(mode, "unrecorded by interval", groups, "of", (end - start) * len(ids))
PY
```
