# Расход диска на Mac за 9–10 декабря

Первый замер после суточной границы зарегистрирован 10 декабря в **09:21:01.527995 UTC**, на 39 мин 37,970153 с позже срока. В этот момент папка `latency/data` занимала **48,841 ГБ из 50 ГБ**. С предыдущей суточной точки объём вырос на **30 814 208 байт**. До квоты оставалось **1 159 382 016 байт**. Объём ровно в 08:41:23.557842 UTC неизвестен. Все размеры указаны в десятичных единицах. [Предыдущий суточный замер](disk-eighth-day-20261209.md) · [Квитанция в JSON](disk-ninth-day-20261210.json)

## Два интервала сравнения

Оба интервала заканчиваются одним физическим замером в 09:21:01.527995 UTC. Плановый срок был рассчитан от фактического суточного замера 9 декабря. Штатная команда для оценки темпа выбирает самый поздний доступный замер от 24 до 24,5 часа до нового снимка. Предыдущая суточная точка отстоит уже на 24 ч 39 мин и в этот диапазон не входит. [Расчёт темпа](../disk_usage.py)

| База 9 декабря, UTC | Байт в начале | До первого замера 10 декабря | Прирост, байт | В пересчёте на 24 ч, байт |
|---|---:|---|---:|---:|
| Предыдущая суточная точка 08:41:23.557842 | 48 809 803 776 | 24 ч 39 мин 37,970153 с | 30 814 208 | 29 988 831 |
| База штатной команды 09:09:25.681763 | 48 810 041 344 | 24 ч 11 мин 35,846232 с | 30 576 640 | 30 332 350 |

Включая обе суточные точки, все **61 из 61** замеров находились выше защитного порога 48,5 ГБ. Минимум составил 48 809 803 776 байт, максимум — 48 840 617 984 байта. В конце периода превышение защитного порога составляло 340 617 984 байта. Оба наблюдаемых темпа ниже порога оповещения 3 ГБ за 24 часа. Следующая суточная граница от фактического замера — **11 декабря 09:21:01.527995 UTC**. [Пороги записи](../disk_policy.py)

## Почему измерение опоздало

По SQLite предыдущий замер перед сроком был в 03:29:28.202305 UTC. Системный журнал питания показывает, что в 08:37:00 UTC Mac вернулся в сон после служебного пробуждения (`Sleep Service Back to Sleep`). Следующее служебное пробуждение (`DarkWake`) началось в 08:52:18 UTC. Поэтому в плановую секунду Mac спал. Пробуждение в 08:52 также не оставило строки замера диска. В 09:21 штатная команда `latency/.venv/bin/python -m latency.disk_usage observe` завершила измерение за 169 мс и сохранила его в SQLite.

В 03:30:40 UTC при сетевом питании была включена временная защита от сна по бездействию (`caffeinate -i`, класс `PreventUserIdleSystemSleep`). В 09:36:22 UTC она всё ещё действовала. Между 03:30:40 и 09:22 UTC журнал macOS содержит 21 переход `Maintenance Sleep` и 9 переходов `Sleep Service Back to Sleep`. Они происходили при действующей защите. В этих записях закрытие крышки не указано. В 09:36 система показывала открытую крышку. Её положение в плановую секунду установить не удалось. Защита завершает работу при переходе на батарею, крайний срок действия 13:40 UTC.

## Как проверить на Mac

SHA-256 исходной локальной квитанции `latency/data/status/disk-20261210-daily-boundary.json` — `3304b04cc4ab07499b55cc93d7c3bd8da6c76dfb7c6badcd586618897b6a6b54`. SHA-256 публичной выписки — `d219f624a9fef171bf561494e3433c750c176708ab790cbc522b75cda924d664`. Выписка содержит времена и показатели проекта. Следующая команда из корня рабочего клона читает сохранённые строки SQLite.

```sh
latency/.venv/bin/python - <<'PY'
from hashlib import sha256
from pathlib import Path
import json
import sqlite3

day = 86_400_000_000_000
start = 1_796_805_683_557_842_000
target = start + day
base = Path("latency")
receipt = base / "audits/disk-ninth-day-20261210.json"
assert sha256(receipt.read_bytes()).hexdigest() == "d219f624a9fef171bf561494e3433c750c176708ab790cbc522b75cda924d664"
doc = json.loads(receipt.read_bytes())
raw = base / "data/status/disk-20261210-daily-boundary.json"
assert sha256(raw.read_bytes()).hexdigest() == doc["source_receipt_sha256"]
db = sqlite3.connect((base / "data/disk-observations.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
end, final = db.execute("SELECT ns,allocated FROM observations WHERE ns>=? ORDER BY ns LIMIT 1", (target,)).fetchone()
assert end - target == doc["observed_late_ns"]
rows = db.execute("SELECT allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns", (start,end)).fetchall()
sizes = [size for size, in rows]
summary = doc["samples_inclusive"]
assert (len(sizes), sum(v >= doc["guard_bytes"] for v in sizes), min(sizes), max(sizes)) == (
    summary["total"], summary["at_or_above_guard"], summary["minimum_bytes"], summary["maximum_bytes"])
comp, first = db.execute("SELECT ns,allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns DESC LIMIT 1",
                         (end-day-day//48,end-day)).fetchone()
for delta, elapsed, name in [(final-sizes[0], end-start, "daily_interval"), (final-first, end-comp, "standard_interval")]:
    assert doc[name]["net_change_bytes"] == delta and doc[name]["elapsed_ns"] == elapsed
    assert doc[name]["normalized_bytes_per_24h"] == round(delta*day/elapsed)
    print(name, delta, round(delta*day/elapsed))
print("samples", len(sizes), "allocated", final, "quota left", doc["quota_bytes"]-final)
PY
```
