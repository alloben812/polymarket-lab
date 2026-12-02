# 11 исходов группы разрыва 12:45 UTC

К 13:10 UTC 2 декабря ещё 62 заявки с неизвестным исполнением получили официальный исход. На всех 11 рынках выиграла выбранная сторона. По каждой заявке подтверждены ноль купленных долей и $0 прибыли, а в свободные средства вернулись ранее удержанные $50. Объём возможной покупки во время разрыва остался неизвестен. [Начало группы, первые два расчёта и верхние границы покупок](gaps_1245.md)

| Время расчёта на Mac, UTC | Победитель | Заявки банка $1 000 | Заявки банка $5 000 |
|---|---|---:|---:|
| 12:55:00.153031 | Cem Christopher Kucukhuseyin | 4 | 4 |
| 12:55:00.153031 | Charo Esquiva Banuls | 0 | 4 |
| 12:55:00.153031 | Valentini Grammatikopoulou | 4 | 4 |
| 13:02:18.675664 | Envy | 0 | 4 |
| 13:02:18.675664 | Aneta Laboutkova | 4 | 4 |
| 13:02:18.675664 | G2 | 2 | 4 |
| 13:02:18.675664 | Hazem Naw | 0 | 4 |
| 13:09:36.763221 | Milos Karol | 4 | 4 |
| 13:09:36.763221 | Filip Misolic | 0 | 4 |
| 13:09:36.763221 | Nour Sahnoun | 0 | 4 |
| 13:09:36.763221 | Leonid Sheyngezikht | 0 | 4 |

Каждая из двух моделей очереди банка $1 000 получила обратно $250 при лимите 0,995 и $200 при 0,990. У малого банка при размещении заявок на G2 хватило средств для двух моделей при 0,995. На шести рынках, где у малого банка указано ноль заявок, обе модели с каждой ценой пропустили размещение по той же причине. Для банка $5 000 возврат составил $550 на каждый из четырёх сценариев.

Итого официально рассчитаны 68 из 300 заявок группы на 13 из 60 рынков. Открыты 232 заявки на **47 уникальных рынках**. Рассчитанные 13 и открытые 47 рынков дают ровно 60, пересечение пусто. В 12:54 открытыми были 294 заявки на 58 рынках.

У 231 открытой заявки на 47 рынках подтверждено ноль долей. Единственная открытая заявка с 10 подтверждёнными долями относится к одному из этих же 47 рынков — NO на Gamba Osaka, CID `0xc6bf6d0566eab8fd179a57cd0c98f82d6da79cd4448ab4df9163226fe26c3ba2`. У банка $5 000 по лимиту 0,990 консервативная очередь дала ноль долей, модель с учётом отмен — 10. В более ранней группе разрыва 10:19 за этот интервал новых официальных расчётов не появилось.

Команда проверяет все расчёты группы за **[12:54, 13:10) UTC**, качество данных об исполнении, отказы по капиталу и возврат резерва. Десять исходов подтверждены по строкам WebSocket и Gamma. Для Grammatikopoulou первым известным официальным источником был каталог Gamma. [Код проверки](settlements_1036.py)

```sh
latency/.venv/bin/python - <<'PY'
from hashlib import sha256
from contextlib import closing
from decimal import Decimal
import json, sqlite3
from latency.postgame.settlements_1036 import ROOT, receipt
A,B,C = '01796216100153031000','01796216520001242000','01796216970015151000'
refs=[]
for ws,i,cat,j in (
    ('01796215800014230000',36701,A,3),
    ('01796215800014230000',36822,A,5),
    (None,None,A,1),
    ('01796216460106789000',39705,B,43103),
    ('01796216161587733000',32161,B,43099),
    ('01796216400036471000',16841,B,43097),
    ('01796216400036471000',28175,B,43101),
    ('01796216580018933000',37264,C,13962),
    ('01796216910001335000',37432,C,13960),
    ('01796216730000858000',24776,C,13958),
    ('01796216820022843000',29659,C,13956),
):
    cat += '.jsonl.zst'
    refs.append(((ws+'.jsonl.zst',i) if ws else None, (cat,j-1), (cat,j)))
r=receipt(start=1796216040000000000,stop=1796217000000000000,sources=refs,
    gap_ns=1796215532769377000,gap_segment='01796215530003478000.jsonl.zst',
    gap_reason='ConnectionClosedError')
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    for stop, target in [(1796216040000000000,(6,2,294,58)), (1796217000000000000,(68,13,232,47))]:
        orders = list(db.execute("""
            SELECT g.cid,g.cell,g.body->>'$.known_filled',s.cid IS NOT NULL
              FROM audit g LEFT JOIN audit s ON s.cid=g.cid AND s.cell=g.cell
               AND s.kind='settled' AND s.at_ns<?
             WHERE g.kind='censored' AND g.at_ns=? ORDER BY g.cid,g.cell
        """, (stop,1796215532769377000)))
        assert len(orders) == len({(cid,cell) for cid,cell,_,_ in orders}) == 300
        paid = [cid for cid,_,_,settled in orders if settled]
        pending = [cid for cid,_,_,settled in orders if not settled]
        assert (len(paid),len(set(paid)),len(pending),len(set(pending))) == target
        assert set(paid).isdisjoint(pending) and len(set(paid+pending)) == 60
        known = {cid for cid,_,n,settled in orders if not settled and Decimal(n)>0}
        zero = {cid for cid,_,n,settled in orders if not settled and Decimal(n)==0}
        assert known <= zero and known == {'0xc6bf6d0566eab8fd179a57cd0c98f82d6da79cd4448ab4df9163226fe26c3ba2'}
        r[str(stop)] = dict(paid_orders=len(paid),paid_markets=len(set(paid)),
                            pending_orders=len(pending),pending_markets=len(set(pending)),
                            paid_pending_overlap=sorted(set(paid)&set(pending)),
                            known_zero_pending_overlap=sorted(known & zero))
print(r['returned_reserve_usd'])
print(sha256((json.dumps(r, sort_keys=True, indent=2)+'\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `d2e3ae741b8048e764273b72e316389b9771fe0ad1e8d4fc0dd3b0ed9ae046e7`.
