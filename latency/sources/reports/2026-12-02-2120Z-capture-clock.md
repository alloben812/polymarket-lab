# 2 декабря. Одна инверсия на 1 мс и шесть футбольных моментов

В запечатанном сегменте `1796246405937` получены 935 274 рыночные строки, 119 служебных сигналов связи и одна строка подключения. В порядке записи обнаружено ровно одно уменьшение местного времени. Оно пришлось на **другой матч**. Строки 672196 и 672197 (нумерация с единицы) содержали изменения цены по YES и NO на победу «Халла» в матче с «Ноттингемом».

| Строка | Тип и сторона | Время приёма Mac, UTC | Время площадки, UTC |
|---:|---|---|---|
| 672196 | market / price_change / YES | 21:26:46.544 | 21:26:46.538 |
| 672197 | market / price_change / NO | 21:26:46.543 | 21:26:46.538 |

Сокетный регистратор отмечает каждое входящее сообщение по системным и монотонным часам. C5 сохраняет местное время, округлённое вниз до миллисекунд. Снижение на 1 мс проходит его порог разрыва, который срабатывает при уменьшении более чем на 50 мс. В этой записи нет метки разрыва. Без сохранённой монотонной отметки причину уменьшения местного времени установить нельзя. [Часы сокетного регистратора](../../market_capture.py) · [Приём и запись C5](../watcher.py)

Проверка первых реакций просматривает весь стакан до разбора отдельных моментов. Она устанавливает флаг при любом уменьшении времени, ещё до фильтра по токенам. Поэтому один переход в матче «Халла» закрыл оценку для всех шести моментов в трёх других матчах, включая пять более ранних. Сохранены двенадцать строк контрактов, по две на момент. На каждой для первой котировки и сделки получен `capture_clock_reversal`. [Разбор сегмента](../analyze.py) · [Правило первых реакций](../first_reaction.py)

| Получение на Mac, UTC | Матч и показание источника | С предыдущего показания, с | Дополнительная причина остановки |
|---|---|---:|---|
| 21:22:31.490 | Манчестер Сити — Лидс, финал 2:0 | 145,229 | Интервал больше 60 с |
| 21:23:01.464 | Челси — Кристал Пэлас, 1:1 | 175,203 | Граница следующего факта |
| 21:24:26.496 | Челси — Кристал Пэлас, 2:1 | 85,032 | Граница следующего факта |
| 21:26:06.599 | Челси — Кристал Пэлас, финал 2:1 | 100,103 | Интервал больше 60 с |
| 21:26:07.173 | Ливерпуль — Сандерленд, 2:1 | 360,912 | Граница следующего факта |
| 21:28:51.536 | Ливерпуль — Сандерленд, финал 2:1 | 164,363 | Интервал больше 60 с |

У всех шести моментов отсутствует время события у издателя. Все шесть интервалов между показаниями превышают 60 с. Для трёх незавершённых матчевых показаний левая граница следующего факта совпадает с получением текущего. Этот контроль выполняется раньше проверки 60 секунд. Повтор на отдельной копии в памяти с отключённым флагом инверсии дал три `overlapping_source_facts` и три `source_interval_exceeds_60s`. По-прежнему ни у одного момента нельзя измерить задержку первой котировки или сделки.

## Воспроизведение

Команда сверяет четыре SHA-256 с запечатанной сводкой, читает сырой стакан в порядке записи и проверяет исходный результат по всем двенадцати строкам.

```sh
PYTHONDONTWRITEBYTECODE=1 nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter
from copy import copy
from hashlib import file_digest
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import market_bindings, reaction_tape, read_feed
from latency.sources.first_reaction import fact_id, reductions

p = DATA / "sources/1796246405937"
saved = json.loads((p.parent / "reduced" / (p.name + ".json")).read_bytes())
with transfer_lock(DATA):
    hashes = {}
    for name in ("manifest.json", "book.jsonl.gz", "sports.jsonl.gz", "metar.jsonl.gz"):
        with (p / name).open("rb") as src:
            hashes[name] = file_digest(src, "sha256").hexdigest()
        assert hashes[name] == (saved["manifest_sha256"] if name == "manifest.json" else saved["files"][name])
    manifest = json.loads((p / "manifest.json").read_bytes())
    markets = market_bindings(manifest)
    labels = {t: (m["slug"], side) for m in manifest["markets"] for side, t in m["tokens"].items()}
    facts = [r["f"] for r in read_feed(p / "sports.jsonl.gz") if r["t"] == "fact"]
    tape = reaction_tape(markets, facts)
    prev, reversals, controls, kinds = None, [], [], Counter()
    for i, row in enumerate(read_feed(p / "book.jsonl.gz"), 1):
        stamp, kind = row["ms"], row["t"]
        event = row.get("e", {})
        here = [i, stamp, kind, event.get("event_type"), labels.get(event.get("asset_id")), event.get("timestamp")]
        if prev and stamp < prev[1]:
            reversals.append([prev, here])
        if kind in ("segment", "gap"):
            controls.append([i, row])
        prev = here
        kinds[kind] += 1
        tape.accept(row)

actual = reductions(markets, facts, tape, saved["end"])
assert actual == {fact_id(f): f["first_reaction"] for f in saved["facts"]}
assert tape.clock_reversal and all(r[k]["quality"] == "capture_clock_reversal" for r in actual.values() for k in ("quote", "trade"))
diagnostic = copy(tape)
diagnostic.clock_reversal = False
other = reductions(markets, facts, diagnostic, saved["end"])
moments = sorted({(f["received_ms"], f["event"], f["key"], f["received_ms"]-f["previous_ms"], other[fact_id(f)]["quote"]["quality"]) for f in facts})
assert len(reversals) == 1 and len(actual) == 12 and len(moments) == 6
assert all(f["source_ms"] is None for f in facts)
assert Counter(x[-1] for x in moments) == {"overlapping_source_facts": 3, "source_interval_exceeds_60s": 3}
assert all(x[3] > 60_000 for x in moments)
print(json.dumps(dict(reversals=reversals, controls=controls, rows=kinds, moments=moments, hashes=hashes), sort_keys=True))
PY
```

| Файл сегмента | SHA-256 |
|---|---|
| book.jsonl.gz | `4918b0c661645dab87836dafda16e71f8e5f5041e936ee28c73043dbd3577599` |
| manifest.json | `016a844bbf415480e1e5ef29918b8c26dd64bd30febde3825c3a177ab27a5b06` |
| metar.jsonl.gz | `f8b23f5bdffc0684a8d5fbb5bd63d2598cfd9c45ea4707b7541edec336125c78` |
| sports.jsonl.gz | `abbe319958ba19368c408c2177d0e29da396c888534e8eab558c18d1f2ece1c5` |

SHA-256 строки JSON, выведенной командой, — `07b7d14bd32f609f3c37e1250a6febbd876fb52f2c94f27716c2eabbbc4997b1`.
