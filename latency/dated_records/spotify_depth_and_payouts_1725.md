# Какие из 526 боковых контрактов Spotify можно было увидеть до расчёта

Через пять секунд после первой зарегистрированной покупки YES на Bad Bunny по $0,98 у **128** боковых контрактов в стакане YES стояли предложения минимум на $50 по ценам до $0,95 включительно. На момент последующей проверки Gamma из этих 128 контрактов **7 выиграли, 120 проиграли, один оставался открытым**. Победа Bad Bunny в главном событии сама по себе не определяла, какие семь контрактов выбрать.

| Прямой стакан YES 1 декабря в 00:27:18.387821 UTC | Позднее выиграл YES | Позднее выиграл NO | Исход ещё неизвестен | Всего |
|---|---:|---:|---:|---:|
| Видны предложения на $50 в пределах лимита | 7 | 120 | 1 | 128 |
| Все предложения дороже $0,95 | 1 | 0 | 2 | 3 |
| Глубина неизвестна | 0 | 395 | 0 | 395 |
| **Всего** | **8** | **515** | **3** | **526** |

Состав списка и состояние стаканов закреплены в записи 1 декабря, до появления результатов. Сведения о выплатах взяты из прямых карточек Gamma, полученных 2 декабря. Глубина показывает деньги в выставленных заявках. В записанной части десятиминутного окна публичных сделок на боковых рынках не было, а полные 600 секунд не покрыты ни у одного контракта. Правило засчитывает исполнение по публичным сделкам между 5-й и 35-й секундами. Для восьми подтверждённых победителей в этом интервале модель купила ноль долей и заработала $0. Возможность реально исполнить покупку по показанным ценам остаётся неизвестной. [Первоначальный снимок](annual_windows.md) · [Прямые карточки Gamma](spotify-direct-1725-20261202.json.gz)

Команда из корня проекта сверяет идентификаторы всех 526 контрактов и обеих сторон с двумя сохранёнными наборами данных.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import json
from latency.dated_records.spotify_settlement_1725 import gamma_catalog

path = Path("latency/dated_records/annual-window-0105-legs-20261201.json.gz")
blob = path.read_bytes()
assert sha256(blob).hexdigest() == "7607592a271469d796d8ae80bd423186f4e9af45b5b97ac45757a090bd14b7b4"
seen = json.loads(gzip.decompress(blob))
_, current, *_ = gamma_catalog()
sides = {cid: row for cid, row in current.items() if row["role"] != "headline"}
assert len(seen) == len(sides) == 526 and {row["cid"] for row in seen} == sides.keys()
counts = Counter()
for row in seen:
    market = sides[row["cid"]]
    assert row["tokens"] == market["tokens"] and row["outcomes"] == market["outcomes"]
    assert row["side_trade_messages"] == 0 and row["full_canonical_ns"] < 600_000_000_000
    payout = market["closed_winner"]
    assert payout in ("Yes", "No") if market["closed"] else payout is None
    counts[row["at_five"]["state"], payout] += 1
for state in ("at_least_50", "all_asks_above_limit", "unknown_depth"):
    print(state, *(counts[state, outcome] for outcome in ("Yes", "No", None)))
PY
```
