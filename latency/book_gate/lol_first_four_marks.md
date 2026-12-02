# Четыре предварительных часа League of Legends охватили два матча

За четыре часа правило двух сделок дало **26 различных сигналов и 15 модельных покупок** при задержке 2 секунды на решение и 1 секунду на исполнение. Для 13 покупок известна переоценка через десять минут. Ещё в 11 случаях подходящих предложений для покупки не оказалось, результат этих сигналов равен нулю. У двух покупок цена для переоценки отсутствует.

| Час UTC, по порядку отбора | Матч с сигналами | Сигналы | Покупки | Сигналы с известным результатом | Известная сумма при $20 / $50 на сигнал |
|---|---|---:|---:|---:|---:|
| 8 ноября, 23:00 | BLG — T1 | 8 | 5 | 6 | −$11,50 / −$28,74 |
| 8 ноября, 22:00 | BLG — T1 | 2 | 0 | 2 | $0 / $0 |
| 5 ноября, 22:00 | DK — BLG | 6 | 3 | 6 | +$19,10 / +$47,76 |
| 9 ноября, 00:00 | BLG — T1 | 10 | 7 | 10 | −$14,45 / −$36,35 |
| **Итого, до округления часовых сумм** | **2 матча** | **26** | **15** | **24** | **−$6,84 / −$17,33** |

Две покупки без десятиминутной цены относятся к разным моментам второй карты BLG — T1. При лимите $50 после входной комиссии они обошлись в $52,125 и $50,025. Куплено соответственно 333,333 и 50,505 доли противоположных исходов. В зарегистрированной формуле стоимость каждой доли через десять минут лежит от $0 до $1. При таком диапазоне цен общий результат по 26 сигналам лежит примерно между **−$119,48 и +$264,36** для лимита $50 и между **−$47,70 и +$105,83** для лимита $20. Две цены относятся к разным моментам времени.

Переоценка учитывает входную комиссию. Денежный результат фактической продажи не измерен. Все четыре часа предварительно отобраны по обороту семейных тегов и не прошли проверку полноты стаканов для основной выборки. На один матч BLG — T1 пришлись 20 из 26 сигналов. Границы рассчитаны только для наблюдавшихся сигналов. [Первый час](lol_first_replay.md) · [Второй](lol_second_replay.md) · [Третий](lol_third_replay.md) · [Четвёртый](lol_fourth_replay.md)

### Проверка по сохранённым квитанциям

Код читает локальные результаты четырёх часов, проверяет SHA-256 запечатанных наборов и уникальность сигналов по рынку, времени и направлению. Для неизвестных цен используются только записанные в модели объёмы и расходы.

```python
from contextlib import closing
from hashlib import sha256
import json
from math import fsum
from latency.book_gate.lol_first_replay import OUT, SEALED, readonly

hours = ("2026-11-08T23", "2026-11-08T22", "2026-11-05T22", "2026-11-09T00")
signals, matches = {}, set()
with closing(readonly(OUT / "coverage.sqlite")) as db:
    for hour in hours:
        records = db.execute(
            "SELECT doc FROM measures WHERE family='lol' AND hour=? ORDER BY cid", (hour,)
        )
        rows = [json.loads(doc) for (doc,) in records]
        packed = json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        assert (len(rows), sha256(packed).hexdigest()) == SEALED[hour]
        for row in rows:
            for signal in row.get("triggers", []):
                key = (row["cid"], signal["t"], signal["direction"])
                assert key not in signals
                signals[key] = signal["fill"]["2000"]
                matches.add(row["event_slug"])
assert len(signals) == 26 and len(matches) == 2
for budget in ("20", "50"):
    fills = [fill[budget] for fill in signals.values()]
    missing = [f for f in fills if f["pnl"] is None]
    known = fsum(f["pnl"] for f in fills if f["pnl"] is not None)
    low = known - fsum(f["cost"] + f["fee"] for f in missing)
    high = low + fsum(f["shares"] for f in missing)
    assert len(missing) == 2 and sum(f["shares"] > 0 for f in fills) == 15
    print(budget, round(known, 2), round(low, 2), round(high, 2))
```
