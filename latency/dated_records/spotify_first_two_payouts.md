# Spotify. Что можно было купить по ленте на двух рынках, которые позже выиграли

2 декабря Gamma подтвердила выплату YES по двум боковым контрактам Spotify. В записи предыдущего дня, через пять секунд после первой покупки YES на Bad Bunny по 0,98, обе книги показывали предложения дешевле лимита 0,95. Однако с пятой по 35-ю секунду в ленте **не было ни одной сделки ни по одному из четырёх токенов**. Модель, которая требует подтверждения исполнения по сделкам, получила $0 купленного объёма по обеим заявкам на $50.

| Контракт с последующей выплатой YES | Лучшее предложение YES на пятой секунде | Весь показанный объём до цены 0,95 | Возраст этого снимка на пятой секунде |
|---|---:|---:|---:|
| Вторая песня в мире — *Babydoll*, Dominic Fike | 496,87 доли по $0,90 | $2 043,30 | 113,207 с |
| Первый альбом в США — *I'm The Problem*, Morgan Wallen | 26,60 доли по $0,93 | $1 777,17 | 0,720 с |

Измеренное окно на часах Mac — **1 декабря 00:27:18.387821–00:27:48.387821 UTC**. На его границах лучшие предложения и последний принятый снимок каждой книги совпадали. Глобального пропуска приёма внутри окна не было. Даже с заранее известными двумя выигравшими сторонами наблюдаемая лента не подтвердила покупку. Неизвестно, исполнилась бы реальная заявка по показанной цене.

Две стороны выбраны по последующим расчётам. В момент измерения Bad Bunny был лишь кандидатом в главном рынке. К срезу каталога 2 декабря в 15:22 UTC исход главного рынка и время публикации Spotify оставались неизвестны. Сигнал 1 декабря служит отдельным наблюдением и не устанавливает начало окна от реакции на релиз. [Первоначальная запись кандидата](annual_windows.md)

### Проверка

Команда проверяет исходы в двух фиксированных квитанциях Gamma, идентичность токенов и хеш запечатанного сегмента. Затем воспроизводит глубину YES на обеих границах интервала и считает принятые в нём сообщения о сделках с обеих сторон. При отдельной проверке по времени площадки в этом сегменте результат тот же.

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import zlib
from latency.dated_records.annual_signals import universe
from latency.dated_records.annual_windows import quote_at_five
from latency.dated_records.recorder import Depth, entries
from latency.run import DATA

root = DATA / "dated-records"
window = json.loads(Path("latency/dated_records/annual-window-0105-20261201.json").read_bytes())["windows"][0]
anchor = window["anchor"]
assert anchor["yes_price"] == "0.98" and anchor["recv_ns"] == 1796084833387821000
lo, hi = (anchor["recv_ns"] + s*10**9 for s in (5, 35))
assert not any(left <= hi and right >= lo for left, right in window["source_gaps_ns"])
file = window["files"][0]
assert file["start_ns"] <= lo <= hi <= file["end_ns"]
path = root / "recorder/segments" / file["file"]
assert hashlib.sha256(path.read_bytes()).hexdigest() == file["sha256"]
refs = [
    ("769881", 1796224930061, "f14b911fab19c54f5d30b567d4150781af3a19143dee1714a472c9fd75a30ff6"),
    ("1426394", 1796224887747, "fe603c639e7377d3ce60234f9c62511714145e4414d84dbcf269f6df844f209e"),
]
markets = {}
with closing(sqlite3.connect((root / "settlement-history.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
    for event, at, expected_sha in refs:
        (blob,) = db.execute("SELECT content_zlib FROM observations JOIN states ON state_sha256=sha256 "
                             "WHERE event_id=? AND received_ms=? AND state_sha256=?", (event, at, expected_sha)).fetchone()
        body = zlib.decompress(blob)
        assert hashlib.sha256(body).hexdigest() == expected_sha
        (winner,) = [m for m in json.loads(body)["markets"] if m["closed"] and
                     dict(zip(json.loads(m["outcomes"]), json.loads(m["outcomePrices"]), strict=True)).get("Yes") == "1"]
        markets[winner["conditionId"]] = winner

depths = {cid: Depth() for cid in markets}
cutoffs = [lo, hi]
received = venue = 0
for kind, wall, _, row in entries(path):
    if kind == "header":
        u = universe(root / "recorder", row)
        ix = {u.tokens[t]["i"]: (cid, side) for cid, m in markets.items()
              for t, side in zip(json.loads(m["clobTokenIds"]), json.loads(m["outcomes"]), strict=True)}
        assert len(ix) == 4
        for i, ts, when, top, bids, asks in row["checkpoints"]:
            if i in ix and ix[i][1] == "Yes":
                depths[ix[i][0]] = Depth([dict(bids), dict(asks)], ts, when, top)
    if kind != "frame":
        continue
    while cutoffs and wall > cutoffs[0]:
        at = cutoffs.pop(0)
        for cid, depth in depths.items():
            quote = quote_at_five(depth)
            print(at, markets[cid]["groupItemTitle"], quote["best_ask"], quote["displayed_usd"],
                  Decimal(at - quote["last_book_receive_ns"]) / 10**9)
    for entry in row:
        if entry[1] not in ix:
            continue
        cid, side = ix[entry[1]]
        if side == "Yes" and entry[0] in ("s", "d"):
            depths[cid].apply(entry, wall)
        if entry[0] == "t":
            received += int(lo <= wall <= hi)
            venue += int(anchor["venue_ms"] + 5000 <= entry[2] <= anchor["venue_ms"] + 35000)
assert not cutoffs and received == venue == 0
print("trade messages", received, venue)
PY
```
