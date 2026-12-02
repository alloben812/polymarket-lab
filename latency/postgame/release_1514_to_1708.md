# Возврат резерва по спортивному разрыву 15:14 UTC, 2 декабря

На 16:53:29 UTC исхода ждали 52 заявки на 11 рынках из группы разрыва 15:14:51.075144. В 16:59:59 рассчитаны 18 заявок на четырёх рынках, в 17:07:17 — ещё 24 на пяти. На отсечке 17:08:29 оставались **10 заявок на двух рынках**.

Во всех 42 рассчитанных заявках выбранная сторона выиграла. До разрыва подтверждено ноль долей. Фактический объём исполнения внутри пропуска остался неизвестным и после публикации исхода. Движок начислил **$0 прибыли на подтверждённых долях** и вернул по **$50 ранее удержанного резерва**. Это величина поступления на бумажный счёт в момент проводки. Каждая комбинация банка, цены и модели очереди ведётся отдельно.

Результат проверки SQLite. Две средние денежные колонки показывают возвраты по порядку времени, последняя — всего на конкретный счёт. `conservative` — консервативная очередь, `estimated_cancels` — очередь с оценкой отмен.

```text
2026-12-02T16:53:29.999741000Z pending orders/markets 52 11
2026-12-02T17:08:29.984789000Z pending orders/markets 10 2
2026-12-02T16:59:59.932078000Z settled orders/markets 18 4
2026-12-02T17:07:17.298728000Z settled orders/markets 24 5
bank|price|queue 16:59:59 / 17:07:17 / total USD
1000|0.990|conservative 50.00 50.00 100.00
1000|0.990|estimated_cancels 50.00 50.00 100.00
1000|0.995|conservative 50.00 50.00 100.00
1000|0.995|estimated_cancels 50.00 50.00 100.00
5000|0.990|conservative 200.00 250.00 450.00
5000|0.990|estimated_cancels 200.00 250.00 450.00
5000|0.995|conservative 150.00 250.00 400.00
5000|0.995|estimated_cancels 150.00 250.00 400.00
```

Команда из корня проекта выбирает заявки по точному времени потери очереди. Для каждой сверяет сторону с победителем, объём, прибыль и проводку с удержанным резервом. Границы определены по последним запечатанным сегментам. SHA-256 вывода `8edf18fc482611611be5d0b7b3826efcb4dce5ba54fd7a3c4674d498659687de`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import defaultdict
from contextlib import closing
from decimal import Decimal as D
import json, sqlite3
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.first_fill import ROOT, utc

gap, before, cutoff = 1796224491075144000, 1796230409999741000, 1796231309984789000
scope = "g.kind='censored' AND g.at_ns=?"
match = "s.kind='settled' AND s.cid=g.cid AND s.cell=g.cell"
cash, markets, counts = defaultdict(lambda: defaultdict(D)), defaultdict(set), defaultdict(int)
with closing(sqlite3.connect((ROOT/"paper.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
    db.execute("BEGIN")
    assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= cutoff
    for at in (before, cutoff):
        pending = f"""SELECT count(*),count(DISTINCT g.cid) FROM audit g WHERE {scope}
                 AND NOT EXISTS (SELECT 1 FROM audit s WHERE {match} AND s.at_ns<=?)"""
        print(utc(at), "pending orders/markets", *db.execute(pending,(gap,at)).fetchone())
    events = f"""SELECT s.at_ns,s.cid,s.cell,g.body,p.body,s.body,m.body
           FROM audit g JOIN audit s ON {match}
           JOIN audit p ON p.cid=g.cid AND p.cell=g.cell AND p.kind='placed'
           JOIN markets m ON m.cid=g.cid WHERE {scope} AND s.at_ns>? AND s.at_ns<=?
           ORDER BY s.at_ns,s.cid,s.cell"""
    seen = set()
    for at,cid,cell,g,p,s,m in db.execute(events,(gap,before,cutoff)):
        g,p,s = map(json.loads, (g,p,s))
        assert (cid,cell) not in seen and s["uncertain"] and p["side"]==s["winner"]
        assert D(g["known_filled"])==D(s["known_shares"])==D(s["known_pnl"])==0
        o = json.loads(m)["orders"][cell]
        assert o["settled_ns"]==at and D(o["possible_fill_upper"])>0
        assert D(o["held_at_payment"])==D(o["cash_paid"])==D(o["cash_release_floor"])==BUDGET
        seen.add((cid,cell))
        markets[at].add(cid)
        counts[at]+=1
        cash[at][cell] += D(o["cash_paid"])
times = sorted(cash)
for at in times:
    print(utc(at), "settled orders/markets", counts[at], len(markets[at]))
print("bank|price|queue", " / ".join(utc(at)[11:19] for at in times), "/ total USD")
for cell in sorted(CELLS):
    amounts = [cash[at][cell] for at in times]
    print(cell, *[format(x,".2f") for x in [*amounts,sum(amounts)]])
PY
```
