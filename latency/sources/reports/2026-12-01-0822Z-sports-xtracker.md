# 4.4. Покрытие спортивного табло и XTracker 1 декабря 2026 года

В двух запечатанных сегментах спортивного канала подряд возникли окна неопределённости. От последнего подтверждения сборщика (при старте — от начала попытки) до открытия сокета суммарно прошло 410,371 и 305,118 с. Между закрытием первого сегмента и началом второго дополнительно прошло 37,066 с. Начало каждого окна, первая ошибка, открытие и длительность выводятся командой ниже по часам приёма Mac в UTC.

| Сегмент UTC | Ошибки → окна до открытия | От подтверждения до открытия | От регистрации первой ошибки до открытия | Спортивные факты |
|---|---:|---:|---:|---:|
| 08:01:32.509–08:11:33.566 | 21 → 14, включая начальное подключение | 13,108–45,559 с | суммарно 154,312 с | 0 |
| 08:12:10.632–08:22:11.694 | 13 → 13 | 21,425–28,212 с | суммарно 61,434 с | 0 |

Первый сегмент содержит 13 `ConnectionError`, 7 `TimeoutError` и 1 `ConnectionResetError`. Последовательные неудачные попытки до одного открытия образуют одно окно. Самое длинное началось в 08:06:23.141. Первая ошибка записана в 08:06:42.607, сокет открылся в 08:07:08.700. Отметка подтверждения следующей ошибки уже указывает на 08:07:24.418. К этому времени сборщик обработал кадр. Время первого кадра после открытия и его содержимое в журнале отсутствуют. После последнего открытия каждого сегмента время следующего кадра в этом сегменте неизвестно.

В манифесте каждого сегмента четыре матча. На 05:00 UTC был назначен Columbia–Delaware State, на 06:00 — Nemiga–MIBR и VAR–DK, на 08:30 — 100T–Fly. Сборщик очищает предыдущий счёт при переподключении. Первое сообщение с распознанным счётом устанавливает базу для сравнения. В файл попадают распознанные изменения и финалы после неё. Во всех четырёх матчах число сохранённых фактов равно нулю. Установить, менялся ли счёт во время этих окон, по записи 4.4 нельзя. [Обработка подключения](../watcher.py) и [сравнение счёта](../feeds.py).

**XTracker.** В первом сегменте принято 16 отдельных ответов по счётчикам, затем в 08:02:53.139 записан `TimeoutError`. В следующем сегменте принято 171 строка `source_poll`. Три серии отслеживались с разным временем запроса. Между крайними ответами по каждой серии её ход неизвестен.

| Период счётчика | Последний ответ до сбоя | Первый после сбоя | Между ответами | Значение до → после |
|---|---|---|---:|---:|
| 24 ноября – 1 декабря | 08:02:41.462 | 08:12:14.780 | 573,318 с | 311 → 311 |
| 27 ноября – 4 декабря | 08:02:33.166 | 08:12:25.472 | 592,306 с | 219 → 219 |
| 30 ноября – 2 декабря | 08:02:30.765 | 08:12:21.718 | 590,953 с | 18 → 18 |

**Точность времени.** В первом сегменте 13 ошибок класса `ConnectionError` зарегистрированы через 18,525–19,480 с после последнего подтверждения. Это согласуется со штатной проверкой тишины через 18 с при ожидании очередного сообщения до секунды. Журнал сохраняет класс ошибки. Точную причину каждого срабатывания и время события на площадке по нему установить нельзя. У двух серверов NTP в пробе около 08:10 нет ответа, у пробы около 08:00 граница ошибки превышает 20 мс. Между соседними пробами разность хода настенных и монотонных часов составила +6 и −16 мс. Интервалы пригодны для описания наблюдения на этом Mac. По пробам на момент среза штатная оценка первого сегмента — `over`, второго — `unknown`. Внешнее UTC с точностью 20 мс для этих записей не подтверждено.

## Повтор по локальным данным

Из корня клона выполнить блок целиком. Сначала он сверяет SHA-256 всех входов, затем печатает каждое окно, число ошибок и фактов, граничные показания трёх счётчиков и данные часов на момент среза.

```sh
(
set -e
shasum -a 256 -c <<'HASHES'
f0bc60542824256afc9124cb70e26f247d9dd14b9286131ada32270f404a251a  latency/data/sources/1796112092509/done.json
985d2d61d2793ea3c06fa0464feeb41a699b35fe7b387608e3c03f6d3ccac817  latency/data/sources/1796112092509/manifest.json
21d71b95f598fc315e2518e126c91f240c7358869287b957c1e0643a79da80a8  latency/data/sources/1796112092509/sports.jsonl.gz
f862caf75a105b274921a4a66708882d1e916bf468af7f9d5c55ac43de82a3ad  latency/data/sources/1796112092509/xtracker.jsonl.gz
666fdea6ab830186fcf33f58f210b8f4a1e06f94370d856ff8f053ec3324444b  latency/data/sources/1796112730632/done.json
79e0d97ba73304cc72802b9bc8ded42aca796c1164894c5d1bf976bc2029040d  latency/data/sources/1796112730632/manifest.json
6cf8e35b82e7abcbf0069c1d2b1f17500e9d620f272441fd4dc0fd3ffac8272f  latency/data/sources/1796112730632/sports.jsonl.gz
65bd248592f0bc42cbe4f227f1be53222b4af51f08f89da1fad9abf55c40d720  latency/data/sources/1796112730632/xtracker.jsonl.gz
535a37dc799cfdf5a0a3ca9a40c5e3026cbf156a58108be14dbfe1820ffd2d78  latency/data/mac-clock/2993520.json
23360f25a7e4d30ad0ef80b35940e3293857e24b48b0488953efc295bd93b50c  latency/data/mac-clock/2993521.json
95d040c806ef6d53dee1b1dbd2e6da0ffaddfd2b0293cc0377adf852b6505b40  latency/data/mac-clock/2993522.json
HASHES
latency/.venv/bin/python - <<'PY'
import gzip
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from latency.clock_quality import ClockSeries, bound

def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds")[11:23]

def stream(folder, name):
    with gzip.open(folder / (name + ".jsonl.gz"), "rt") as lines:
        return list(map(json.loads, lines))

base = Path("latency/data")
polls = []
clocks = [json.loads((base / "mac-clock" / f"{slot}.json").read_text())
          for slot in (2993520, 2993521, 2993522)]
for chunk in (1796112092509, 1796112730632):
    folder = base / "sources" / str(chunk)
    end = json.loads((folder / "done.json").read_text())["end"]
    manifest = json.loads((folder / "manifest.json").read_text())
    games = {m["game"]: (m["event"], utc(m["scheduled_ms"]))
             for m in manifest["markets"] if "game" in m}
    print("segment", utc(chunk), utc(end), "games", games,
          "clock", ClockSeries(clocks).classify(chunk, end))
    rows = stream(folder, "sports")
    alarms = [r for r in rows if r["t"] == "gap"]
    delay = [r["ms"] - r["uncertain_since"] for r in alarms if r["reason"] == "ConnectionError"]
    print("errors", Counter(r["reason"] for r in alarms), "detection range ms", min(delay), max(delay),
          "facts", sum(r["t"] == "fact" for r in rows))
    first_error = None
    widths = []
    after_alarm = []
    print("confirmation_or_start | first_error | socket_open | span_ms")
    for r in rows:
        if r["t"] == "gap" and first_error is None:
            first_error = r
        elif r["t"] == "segment" and first_error is not None:
            start, alarm, opened = first_error["uncertain_since"], first_error["ms"], r["ms"]
            widths.append(opened - start)
            after_alarm.append(opened - alarm)
            print(utc(start), utc(alarm), utc(opened), widths[-1])
            first_error = None
    assert first_error is None
    print("windows", len(widths), "total ms", sum(widths), "after error ms", sum(after_alarm))
    by_event = defaultdict(list)
    xrows = stream(folder, "xtracker")
    print("XTracker", Counter(r["t"] for r in xrows))
    for r in xrows:
        if r["t"] == "gap":
            print("XTracker error", utc(r["ms"]), r["reason"])
        elif r["t"] == "source_poll":
            by_event[r["event"]].append(r)
    polls.append(by_event)

assert polls[0].keys() == polls[1].keys()
for name in sorted(polls[0]):
    left, right = polls[0][name][-1], polls[1][name][0]
    print(name, utc(left["ms"]), utc(right["ms"]), right["ms"] - left["ms"], left["total"], right["total"])
for row in clocks:
    print("NTP", utc(row["end_ms"]), "bounds ms", bound(row), "within-probe step ms", row["step_ms"])
for left, right in zip(clocks, clocks[1:]):
    print("wall minus monotonic elapsed ms", (right["end_ms"] - left["end_ms"]) - (right["mono_ms"] - left["mono_ms"]))
PY
)
```
