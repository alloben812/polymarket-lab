# На футболе FCK — SCF прибыль зависела от модели очереди

2 декабря в 20:55:47 UTC завершился расчёт контракта на победу FCK (`dfb-fck-scf-2026-12-02-fck`). Официально выиграла сторона **NO**. Две модели с банком $5 000 и оценкой отмен успели полностью купить NO до разрыва спортивной ленты. При лимите $0,990 результат составил **+$0,50500**, при $0,995 — **+$0,25125**. В консервативной очереди до разрыва подтверждено ноль купленных долей, а объём возможного исполнения в разрыве остаётся неизвестным. [Состояние позиций и учёт разрыва в 19:53](gap_1953.md)

В 18:45:01 UTC две очереди каждой цены начали с одинаковым объёмом впереди — 3 470,25 доли на уровне $0,990 и 12 800 на $0,995. К 18:49:03.136613 модель с оценкой отмен уменьшила очередь до нуля на обоих уровнях. В этот момент на противоположной стороне YES прошла покупка 100 долей по $0,010. По правилам симуляции это соответствует продаже NO по $0,990. Консервативная модель по-прежнему учитывала весь начальный объём впереди. Две последующие публичные покупки YES по $0,012 и $0,010 тоже не исчерпали её очередь. [Правила исполнения](engine.py)

| Банк | Лимит | Очередь | Доли, подтверждено–максимум | Возвращено в 19:53 | Зачислено при расчёте | Подтверждённая прибыль |
|---:|---:|---|---:|---:|---:|---:|
| $1 000 | $0,990 | Обе по отдельности | 0, пропуск по капиталу | $0 | $0 | $0 |
| $1 000 | $0,995 | Обе по отдельности | 0, пропуск по капиталу | $0 | $0 | $0 |
| $5 000 | $0,990 | Консервативная | 0–50,50 | $0 | $50 резерва | $0 |
| $5 000 | $0,990 | С оценкой отмен | 50,50 | $0,00500 | $50,50 | +$0,50500 |
| $5 000 | $0,995 | Консервативная | 0–50,25 | $0 | $50 резерва | $0 |
| $5 000 | $0,995 | С оценкой отмен | 50,25 | $0,00125 | $50,25 | +$0,25125 |

В 19:53:39.269964 консервативные заявки вошли в группу из 372 заявок с потерянной очередью. Обе покупки по оценке отмен завершились до этой границы. Себестоимость составила $49,99500 и $49,99875 соответственно. Модель учитывает нулевую комиссию пассивной заявки. У консервативных счетов возможная прибыль при полном исполнении имеет те же верхние границы $0,50500 и $0,25125. У моделей с оценкой отмен результат зависит от предположения о том, какая часть снятого публичного объёма стояла впереди собственной заявки.

Gamma указала временем закрытия **20:53:19.000 UTC**. Сообщение WebSocket о победителе получено в **20:54:21.394059**, карточка Gamma с тем же токеном — в **20:55:46.290**, проводка в движке — в **20:55:47.193592**.

### Проверка

Команда из корня проекта сопоставляет три исходные сделки, две независимые записи исхода и журнал восьми счетов. Строки в сегментах считаются с нуля. Вывод содержит хеши всех четырёх использованных сегментов. SHA-256 результата — `bc7116c9ee1f0a196b2b9773feb8c013fedcfa66b7af0d700ea207704164bfb2`.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.settlements_1036 import confirmed_shares
from latency.run import DATA

cid = "0xd06b7e0c00756ed0c1c3a8454bf5a98f845f8acf34755977529800f97a8c8073"
gap, paid = 1796241219269964000, 1796244947193592000
ws = ("01796244840027571000.jsonl.zst",23000)
gamma = "01796244930011484000.jsonl.zst"
refs = [ws,(gamma,20799),(gamma,20800)]
db = sqlite3.connect((ROOT/"paper.sqlite").as_uri()+"?mode=ro",uri=True)
db.execute("BEGIN")
rows = audit_rows(db,cid,paid+1)
assert not {r["kind"] for r in rows} & {"payout_revoked","outcome_conflict","late_official_close"}
trades = sorted({(r["segment"],r["body"]["row"]) for r in rows if r["kind"]=="eligible_print"})
assert len(trades)==3
with transfer_lock(DATA):
    wire, hashes = read_evidence(ROOT, refs+trades)
w,m,s = [wire[k] for k in refs]
assert (w["kind"],m["kind"],s["kind"]) == ("market_resolved","market","settlement")
assert w["condition_id"] == m["condition_id"] == s["condition_id"] == cid
assert w["winner_token"] == m["winner_token"] == s["winner_token"] and s["recv_ns"] == paid
print(m["slug"],m["outcomes"][m["tokens"].index(s["winner_token"])],
      utc(m["closed_ms"]*10**6),utc(w["recv_ns"]),utc(m["source_received_ms"]*10**6),utc(paid))
for ref in trades:
    t = wire[ref]
    print(ref,utc(t["recv_ns"]),m["outcomes"][m["tokens"].index(t["asset_id"])],t["side"],t["price"],t["size"])
orders = json.loads(db.execute("SELECT body->'$.orders' FROM markets WHERE cid=?",(cid,)).fetchone()[0])
for cell,(_,price,model) in sorted(CELLS.items()):
    hist = [r for r in rows if r["cell"]==cell]
    ev = {r["kind"]:r for r in hist}
    if "placed" not in ev:
        assert ev["not_placed"]["body"]["reason"]=="capital" and cell not in orders
        print(cell,"capital"); continue
    p=ev["placed"]; pr=[r for r in hist if r["kind"]=="eligible_print"]
    assert p["body"]["side"]==m["winner_token"] and p["at"]==1796237101000000000
    known=confirmed_shares(pr,wire,m,p,gap)
    o=orders[cell]; z=ev["settled"]; cap=D(o["possible_fill_upper"])
    assert z["at"]==o["settled_ns"]==paid and cap==D(p["body"]["shares"])
    assert known==D(z["body"]["known_shares"]) and known*(1-price)==D(z["body"]["known_pnl"])
    uncertain=model=="conservative"
    end=ev["censored" if uncertain else "order_end"]
    assert end["at"]==gap and z["body"]["uncertain"]==uncertain
    assert known==(0 if uncertain else cap)
    dust=D(end["body"].get("released","0"))
    assert D(o["held_at_payment"])==BUDGET-dust
    assert D(o["cash_paid"])==BUDGET-dust+D(z["body"]["known_pnl"])
    print(cell,"initial/first queue",p["body"]["ahead"],pr[0]["body"]["ahead_before"],
          "known/cap",known,cap,"earlier/now/PnL",dust,o["cash_paid"],z["body"]["known_pnl"])
print(sorted(hashes.items()))
PY
```
