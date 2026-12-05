# Двое суток без ленты сделок и стаканов у бумажного котировщика

**К утру 5 декабря Mac пропустил 2 880 минут подряд по каждому из двух источников C13.** Лента сделок пропала на четыре минуты раньше стаканов. Во вторые сутки ни одна из стратегий А, Б и В не получила свежей цены ни для одного из своих 1 440 решений. В каждом часовом отборе корзины остались пустыми. По этому интервалу нельзя оценить доходность стратегии или оборот площадки.

| Источник | Начало вторых суток, UTC | Конец, не включая, UTC | Минут с данными |
|---|---|---|---:|
| Публичная лента сделок | 4 декабря 03:24 | 5 декабря 03:24 | 0 из 1 440 |
| Снимки стаканов | 4 декабря 03:28 | 5 декабря 03:28 | 0 из 1 440 |

Последняя подтверждённая минута ленты началась 3 декабря в 03:23 UTC. Последний снимок стаканов получен в 03:27:59.466 UTC. Проверка сверила хеши этих файлов и физическое отсутствие данных в двух последовательных суточных интервалах каждого источника. Для книг за вторые сутки есть все 1 440 квитанций. В 1 420 причиной пропуска указан дисковый порог, в оставшихся 20 — резерв времени под макрорелиз 4 декабря с 13:20 до 13:40 UTC. Причину пропуска ленты эти отметки не устанавливают. [Квитанции первых суток](20261204-first-day-without-market-data.md)

## Что можно измерить на 855 фиксированных рынках

За вторые сутки отсутствуют все **1 231 200** возможных пар «рынок и минута». За двое суток их **2 462 400**. Внутри второго интервала по 23 полным часам проверены 46 строк почасового CSV. В обоих режимах расчёта пропущены одни и те же 1 179 900 наблюдений за полные часы, 27 360 за первые 32 минуты и 23 940 за последние 28 минут. Число наблюдений и сумма весов для всех трёх показателей равны нулю. Доля рынков без конкурента и доля потенциальной награды неизвестны.

## Что ограничивало запись

К первому замеру после 48 часов дисковой паузы исследовательские данные занимали 48 613 027 840 байт из 50 000 000 000. Все 194 замера с момента первого превышения были выше порога остановки 48,5 ГБ. Между первыми замерами после 24 и 48 часов прошло 24 ч 15,786 с, объём вырос на 44 257 280 байт. До общей квоты оставалось 1 386 972 160 байт. [Первое превышение и условия возобновления записи](../../audits/disk-guard-20261203.md)

## Шесть бумажных счетов

За вторые сутки А, Б и В учли по 1 440 минут в каждом из двух интервалов. По ленте последнюю минуту все три реестра записали к **03:44:01.963 UTC**, по стаканам — к **03:48:01.734 UTC**. На всех шести счетах за каждый интервал число новых заявок, исполнений и официальных расчётов равно нулю. Комиссия за зарегистрированные исполнения равна $0. Свободные средства, резерв и себестоимость купленных долей совпадали с начальными в каждой минуте.

На начало и конец обоих интервалов модели учитывали купленные доли на **26 разных рынках**. У 10 рынков объём исполнения прежних заявок оставался неизвестным. Четыре рынка входят в обе группы, всего отслеживались 32. Ни у одного из 26 рынков с подтверждёнными долями не было недавней средней цены на этих границах. Выручку от продажи после комиссии, прибыль за сутки и фактическую выплату награды определить нельзя. У каждого из шести счетов свой условный бюджет $200. [Квитанция ленты](20261205-gap-tape-second-24h.json) · [Квитанция стаканов](20261205-gap-books-second-24h.json)

## Что видно на панели после 04:00 UTC

До 04:00 UTC на панели ещё был виден час 3 декабря с 03:00 до 04:00 UTC. За первые 28 минут этого часа регистратор успел сохранить стаканы. При оценке к 30-й секунде было 14 537 наблюдений конкуренции, при оценке по фактически полученной книге — 17 109. Эти данные сохранились в почасовом CSV и в [предыдущем снимке панели](https://github.com/alloben812/polymarket-lab/blob/6f2142132165c07bf903686303304637ae1efba0/latency/codex-status.json).

В снимке от 5 декабря 04:00:59 UTC впервые ни один из 48 полных часов на графике не содержит измерений. График теперь начинается 3 декабря в 04:00 UTC. Все 96 строк совпали с почасовым CSV. Для всех трёх показателей поле доли равно `null`, число наблюдений равно нулю. По графику сейчас нельзя сказать, есть ли конкуренты на этих рынках. [Снимок после смены окна](https://github.com/alloben812/polymarket-lab/blob/579994e8628e2e328868435bc4a852e1a862477c/latency/codex-status.json)

<details>
<summary>Повторить сравнение публичных снимков с локальным CSV</summary>

```sh
latency/.venv/bin/python - <<'PY'
import csv
import json
import subprocess
from pathlib import Path

def rows(commit):
    raw = subprocess.check_output(["git", "show", commit + ":latency/codex-status.json"])
    return json.loads(raw)["reward_pool_share_hourly"]["rows"]

before = rows("6f2142132165c07bf903686303304637ae1efba0")
after = rows("579994e8628e2e328868435bc4a852e1a862477c")
assert before[2:] == after[:-2] and len(after) == 96
with Path("latency/data/rewards/hourly_pool_share/hourly.csv").open(newline="") as f:
    history = {(r["hour_utc"], r["mode"]): r for r in csv.DictReader(f)}
for r in after:
    source = history[r["hour_utc"], r["mode"]]
    for key, value in r.items():
        if value is None:
            assert source[key] == ""
        else:
            assert type(value)(source[key]) == value
    for metric in ("empty", "best", "half"):
        assert r[metric + "_n"] == float(source[metric + "_rate_denominator"]) == 0
        assert r[metric + "_share"] is None and r[metric + "_rate_weighted"] is None
print([(r["mode"], r["recorded_minutes"], r["empty_n"]) for r in before[:2]])
print(len(after), sum(r["recorded_minutes"] for r in after))
PY
# [('by_30s', 28, 14537), ('observed', 28, 17109)]
# 96 0
```

</details>

## Повтор расчёта

Из корня рабочего клона на Mac. Каждая команда дала одинаковый результат дважды. [Промежуточные отсечки учёта](https://github.com/alloben812/polymarket-lab/blob/eb75ce3b118c12438bc4fe9d988b1fb5007acf21/latency/rewards/reports/20261205-second-day-without-market-data.md)

```sh
set -o pipefail
latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h tape --day 2 --ledger-end 2026-12-05T03:24Z | shasum -a 256
# f97b4854cf43c692787f6c699adeee5835d51f11c713c52871499f75348aa95c
latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h books --day 2 --ledger-end 2026-12-05T03:28Z | shasum -a 256
# 6a31591447d53b9e08107f45370170b3a4d01f33d1e8d0b3bb9e2df2602bad27
```

<details>
<summary>Сверить незакрытые позиции по реестрам А, Б и В</summary>

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_receipt import HOME, account_home, unpack
from latency.rewards.window_coverage import minute

def exposure(at):
    held, uncertain, priced = set(), set(), set()
    for strategy in "ABV":
        with closing(read_only(account_home(HOME, strategy) / "paper.sqlite")) as db:
            row = db.execute("SELECT audit FROM accounted WHERE minute=?", (minute(at),)).fetchone()
        for state in unpack(row[0])["summary"].values():
            owned = [p for p in state["open_inventory"] if p["yes_shares"] + p["no_shares"] > 0]
            held.update(p["cid"] for p in owned)
            uncertain.update(state["uncertain_markets"])
            priced.update(p["cid"] for p in owned if p["mark_ms"] is not None)
            assert state["inventory_mark_pnl_usd"] is None
    return held, uncertain, priced

cuts = ["2026-12-04T03:23Z", "2026-12-04T03:27Z", "2026-12-05T03:23Z", "2026-12-05T03:27Z"]
held, uncertain, priced = exposure(cuts[0])
assert all(exposure(at) == (held, uncertain, priced) for at in cuts[1:])
print(len(held), len(uncertain), len(held & uncertain), len(held | uncertain), len(priced))
PY
# 26 10 4 32 0
```

</details>

<details>
<summary>Сверить минутные квитанции, почасовой CSV и размер архива на Mac</summary>

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from hashlib import sha256
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.hourly_pool_share import ROOT
from latency.rewards.reports.verify_pool_hour import verify
from latency.rewards.window_coverage import minute

start, end = map(minute, ("2026-12-04T03:28Z", "2026-12-05T03:28Z"))
first_hour, last_hour = (start + 59) // 60 * 60, end // 60 * 60
digest, totals = sha256(), Counter()
with transfer_lock(DATA):
    for tick in range(start, end):
        digest.update((ROOT / "slots" / f"{tick}.json").read_bytes())
    for hour in range(first_hour, last_hour, 60):
        result = verify(hour)
        assert len(result["minutes_without_source"]) == 60
        for row in result["rows"]:
            assert row["cohort_markets"] == 855 and row["recorded_minutes"] == 0
            for metric in ("empty", "best", "half"):
                assert row[metric + "_n"] == row[metric + "_rate_denominator"] == 0
                assert row[metric + "_share"] is None and row[metric + "_rate_weighted"] is None
            totals[row["mode"]] += row["unrecorded_market_minutes"]
print(digest.hexdigest(), dict(totals), (first_hour - start) * 855, (end - last_hour) * 855)
PY
# 71ec31a6afa8d15cd1464bc3727bea16e7c36de12274bdcbb2713ecc92117df4
# by_30s 1179900, observed 1179900, края 27360 и 23940

latency/.venv/bin/python - <<'PY'
from contextlib import closing
from latency.disk_policy import RECORDER_STOP, DATA_LIMIT
from latency.disk_usage import DAY, iso
from latency.rewards.age_spread import read_only
from latency.run import DATA

with closing(read_only(DATA / "disk-observations.sqlite")) as db:
    ns, size = db.execute("SELECT ns,allocated FROM observations WHERE allocated>=? ORDER BY ns LIMIT 1", (RECORDER_STOP,)).fetchone()
    for offset in (0, DAY, 2 * DAY):
        row = db.execute("SELECT ns,allocated FROM observations WHERE ns>=? ORDER BY ns LIMIT 1", (ns + offset,)).fetchone()
        print(row[0], iso(row[0]), row[1], DATA_LIMIT - row[1])
    last = row[0]
    print(db.execute("SELECT count(*),min(allocated),sum(allocated>=?) FROM observations WHERE ns BETWEEN ? AND ?", (RECORDER_STOP, ns, last)).fetchone())
PY
# ns                   объём, байт
# 1796268467367599000   48504684544
# 1796354873030094000   48568770560
# 1796441288816258000   48613027840
# 194 замера, минимум 48504684544, все 194 на уровне порога или выше.
```

</details>
