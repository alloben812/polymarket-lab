# В группе 12:45 остался один рынок — FORZE Reload против Lunacy Team

К **15:08 UTC 2 декабря** официальный исход получили 292 из 300 бумажных заявок на 59 из 60 рынков группы. Последним рассчитанным к этой отсечке стал рынок победы Даниэля Жада: Gamma подтвердил исход и движок провёл его для четырёх заявок в 15:00:08.490009. По всем 59 рассчитанным рынкам выиграла выбранная сторона. Подтверждённая прибыль по группе равна $0,10 в сценарии банка $5 000 с лимитом 0,990 и оценкой отмен. У остальных семи сценариев она равна $0. [Покупка и выплата по Gamba NO](acle_settlement_1400.md)

Каждая из восьми моделей ждала один и тот же рынок CS2 — победу **Lunacy Team** над FORZE Reload. Ни одна из них не подтвердила покупку на этом рынке до потери очереди. До отсечки движок не получил события закрытия. Во время пропуска могли исполниться от 0 до 50,50 доли по лимиту 0,990 или от 0 до 50,25 по 0,995. [Исходный разрыв и размеры заявок](gaps_1245.md)

| Банк, $ | Лимит | Очередь | Нижняя … верхняя граница группы при победе Lunacy Team, $ | Нижняя … верхняя граница при победе FORZE Reload, $ |
|---:|---:|---|---:|---:|
| 1 000 | 0,990 | Консервативная | 0 … +8,58500 | −49,99500 … +8,08000 |
| 1 000 | 0,990 | С учётом отмен | 0 … +8,08000 | −49,99500 … +7,57500 |
| 1 000 | 0,995 | Каждая очередь | 0 … +4,27125 | −49,99875 … +4,02000 |
| 5 000 | 0,990 | Консервативная | 0 … +30,30000 | −49,99500 … +29,79500 |
| 5 000 | 0,990 | С учётом отмен | +0,10000 … +29,79500 | −49,89500 … +29,29000 |
| 5 000 | 0,995 | Каждая очередь | 0 … +14,32125 | −49,99875 … +14,07000 |

Диапазоны охватывают **только группу заявок с потерей очереди в 12:45**, для каждого счёта отдельно. На уже выигравших рынках нижняя граница учитывает подтверждённые доли, верхняя допускает заполнение до лимитного размера. Если Lunacy Team проиграет, полная покупка на открытом рынке даёт наибольший возможный убыток, а нулевое исполнение сохраняет результат рассчитанных рынков. Объём сделок во время разрыва остаётся неизвестен при любом результате матча.

Команда читает первичную запись списка сторон рынка, выплату Жада и замороженный срез журнала. Она проверяет сторону, подтверждённый объём и результат всех 300 заявок и считает границы с десятичной арифметикой.

```sh
latency/.venv/bin/python - <<'PY'
from collections import defaultdict
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json, sqlite3
from latency.postgame.first_fill import ROOT, read_evidence
from latency.postgame.engine import CELLS

gap, stop = 1796215532769377000,1796224080000000000
info=('01796116110011227000.jsonl.zst',10823)
closed=('01796223600120863000.jsonl.zst',13849)
payout=(closed[0],closed[1]+1)
raw, hashes=read_evidence(ROOT,[info,closed,payout])
m,j,s=[raw[k] for k in (info,closed,payout)]
assert m['slug']=='cs2-forzer-lt-2026-12-02' and m['outcomes']==['FORZE Reload','Lunacy Team']
assert j['closed'] and j['kind']=='market' and s['kind']=='settlement'
assert all(j[k]==s[k] for k in ('condition_id','winner_token','recv_ns','closed_ms'))
assert j['outcomes'][j['tokens'].index(j['winner_token'])]=='Daniel Jade'
known=defaultdict(D); closed_upper=defaultdict(D); open_order={}; paid=set(); pending=set(); seen=set()
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT max(through) FROM segments').fetchone()[0]>=stop
    assert not db.execute("SELECT 1 FROM audit WHERE cid=? AND kind='market_closed' AND at_ns<? LIMIT 1",(m['condition_id'],stop)).fetchone()
    assert not db.execute("""SELECT 1 FROM audit WHERE kind IN ('outcome_conflict','payout_revoked') AND at_ns<?
        AND cid IN (SELECT cid FROM audit WHERE kind='censored' AND at_ns=?) LIMIT 1""",(stop,gap)).fetchone()
    recent = []
    for cid,cell,b,raw_order,stamp,seg,settle in db.execute("""
        SELECT g.cid,g.cell,g.body,p.body,s.at_ns,s.segment,s.body FROM audit g
          JOIN audit p ON g.cid=p.cid AND g.cell=p.cell AND p.kind='placed' AND p.at_ns<g.at_ns
          LEFT JOIN audit s ON g.cid=s.cid AND g.cell=s.cell AND s.kind='settled' AND s.at_ns<?
         WHERE g.at_ns=? AND g.kind='censored' ORDER BY g.cid,g.cell""",(stop,gap)):
        assert (cid,cell) not in seen
        seen.add((cid,cell))
        p=json.loads(raw_order);size,price=D(p['shares']),D(p['price'])
        filled=D(json.loads(b)['known_filled']);assert 0<=filled<size
        if stamp is None:
            assert cid==m['condition_id'] and p['side']==m['tokens'][1] and filled==0
            open_order[cell]=(size,price);pending.add(cid)
            continue
        z=json.loads(settle); assert z['uncertain'] and z['winner']==p['side']
        assert D(z['known_shares'])==filled and D(z['known_pnl'])==filled*(1-price)
        paid.add(cid);known[cell]+=D(z['known_pnl']);closed_upper[cell]+=size*(1-price)
        if stamp>=1796223180000000000:
            assert cid==s['condition_id'] and stamp==s['recv_ns'] and seg==payout[0] and z['winner']==s['winner_token']
            recent.append(cell)
assert len(seen)==300 and len(paid)==59 and len(pending)==1 and paid.isdisjoint(pending)
assert len(recent)==4 and set(open_order)==set(CELLS)
bounds={}
for cell,(size,price) in sorted(open_order.items()):
    bounds[cell]=list(map(str,(known[cell],closed_upper[cell]+size*(1-price),known[cell]-size*price,closed_upper[cell])))
result={'bounds_win_low_high_loss_low_high':bounds,'last_cid':m['condition_id'],'source_sha256':hashes,'known_outcomes':len(paid),'orders':len(seen)}
print(bounds)
print(sha256((json.dumps(result,sort_keys=True,indent=2)+'\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `facc36f18eb653f853917be2688b540c58bdfd2a9b65e922f9c3694dead709d0`.
