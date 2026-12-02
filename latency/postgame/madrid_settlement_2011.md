# После счёта 0:4 площадка подтвердила три исхода матча «Реал Сосьедад» — «Реал Мадрид»

2 декабря регистратор спортивных счётов получил признак окончания матча в **19:53:23.130 UTC**. Через **18 минут 16,597 секунды**, в **20:11:39.727**, на Mac пришли три карточки Gamma с официальными исходами. Прямые сообщения о победителях по WebSocket поступили раньше карточек. [Первичная проверка счёта и решений до разрыва](independent_feeds_1953.md)

| Рынок | Исход | Время закрытия по Gamma, UTC | Получение исхода по WebSocket, UTC | Бумажные заявки |
|---|---|---|---|---:|
| Победа «Реал Сосьедада» | NO | 20:08:25.000 | 20:09:26.062534 | 6 на NO |
| Ничья | NO | 20:08:25.000 | 20:09:25.664857 | 4 на NO |
| Победа «Реал Мадрида» | YES | 20:09:40.821 | 20:10:15.472124 | 0, все восемь вариантов пропустили несогласованный стакан |

Все десять бумажных заявок поставлены в 19:45:01 UTC и потеряли наблюдаемую очередь в 19:53:39.269964. Каждая была на выигравшей стороне, но по каждой доказано **0 купленных долей и $0 прибыли**. В 20:11:40.334779 движок освободил резерв. В таблице отдельный результат для каждого счёта. Обе модели очереди дали одинаковые суммы. [Правила расчёта](engine.py)

| Банк и лимит | Рассчитано заявок | Возврат резерва на счёт | Верхняя граница модельной прибыли при неизвестном объёме |
|---|---:|---:|---:|
| $1 000 / $0,990 | 0 | $0 | $0 |
| $1 000 / $0,995 | 1 | $50 | $0,25125 |
| $5 000 / $0,990 | 2 | $100 | $1,01000 |
| $5 000 / $0,995 | 2 | $100 | $0,50250 |

Граница предполагает максимально разрешённое исполнение каждой заявки по лимиту, по 50,50 или 50,25 доли. Вероятность и фактический объём исполнения во время разрыва неизвестны. Обе выигравшие стороны относятся к одному матчу.

## Проверка

Из корня проекта следующая команда проверяет совпадение выигравшего токена по двум сохранённым источникам. Для каждого из восьми счетов она сверяет известные доли, выплаченный резерв и верхнюю границу по округлённому размеру заявки. SHA-256 полного вывода — `16acda6d3f304f9269820bdbbb03295c6ac2a5a24f5c7e98ff5638c26d842123`.

```sh
latency/.venv/bin/python - <<'PY'
import json, sqlite3
from decimal import Decimal as D
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import CELLS
from latency.postgame.first_fill import ROOT, read_evidence, utc
from latency.run import DATA

files = [n + ".jsonl.zst" for n in
         ("01796242140042153000", "01796242200063317000", "01796242290001035000")]
ws = [(files[0], 20433), (files[0], 20210), (files[1], 11572)]
refs = ws + [(files[2], i) for i in range(9105, 9111)]
with transfer_lock(DATA):
    raw, hashes = read_evidence(ROOT, refs)
summary = {cell: [0, D(0), D(0)] for cell in CELLS}
db = sqlite3.connect((ROOT/"paper.sqlite").as_uri() + "?mode=ro", uri=True)
db.execute("BEGIN")
for i, ref in enumerate(ws):
    m, s = (raw[files[2], j] for j in (9105 + 2*i, 9106 + 2*i))
    w = raw[ref]
    assert (w["kind"], m["kind"], s["kind"]) == ("market_resolved", "market", "settlement")
    assert w["condition_id"] == m["condition_id"] == s["condition_id"]
    assert w["winner_token"] == m["winner_token"] == s["winner_token"]
    cid, when = m["condition_id"], s["recv_ns"]
    print(m["slug"], m["outcomes"][m["tokens"].index(m["winner_token"])],
          utc(m["closed_ms"]*10**6), utc(w["recv_ns"]), utc(m["source_received_ms"]*10**6), utc(when))
    positions = json.loads(db.execute("SELECT body->'$.orders' FROM markets WHERE cid=?", (cid,)).fetchone()[0])
    rows = db.execute("""SELECT s.cell,s.body,p.body,p.at_ns,g.at_ns FROM audit s
          JOIN audit p USING(cid,cell) JOIN audit g USING(cid,cell) WHERE s.cid=?
          AND s.at_ns=? AND s.kind='settled' AND p.kind='placed' AND g.kind='censored'""", (cid,when))
    for cell,body,order,placement,gap in rows:
        a, p, o = json.loads(body), json.loads(order), positions[cell]
        assert p["side"] == a["winner"] == m["winner_token"] and a["uncertain"]
        assert (placement,gap) == (1796240701000000000,1796241219269964000)
        assert D(a["known_shares"]) == D(a["known_pnl"]) == 0 and o["settled_ns"] == when
        assert D(o["held_at_payment"]) == D(o["cash_paid"]) == 50
        assert D(o["possible_fill_upper"]) == D(p["shares"])
        item = summary[cell]
        item[0] += 1
        item[1] += D(o["cash_paid"])
        item[2] += D(o["possible_fill_upper"]) * (1 - D(p["price"]))
    print("Пропуски", db.execute("""SELECT body->>'$.reason',count(*) FROM audit
        WHERE cid=? AND kind='not_placed' AND at_ns<=? GROUP BY 1""", (cid,when)).fetchall())
for k,v in sorted(summary.items()): print(k, *v)
print(sorted(hashes.items()))
PY
```
