# Gamba Osaka NO выиграл. Расчёт частичной покупки группы 12:45

Биржа отметила закрытие рынка победы Gamba Osaka в **13:57:02.642 UTC** 2 декабря. На Mac сообщение WebSocket с выигравшим токеном NO пришло в **13:57:24.422119**. Каталог Gamma подтвердил этот же токен в **14:00:47.021**, бумажный движок провёл расчёт в **14:00:48.030209**. Это единственная заявка из 300, потерявших очередь в 12:45, у которой до разрыва была доказана частичная покупка. Десять долей по $0,990 приобретены только в модели с оценкой отмен. [Исходная сделка, очередь и отказы остальных счетов](acle_partial_1254.md)

| Банк $5 000, лимит $0,990 | Подтверждено долей | Ещё могло исполниться во время разрыва | Подтверждённая прибыль, $ | Возможный итог по этой заявке, $ | Возврат в свободные средства, $ |
|---|---:|---:|---:|---:|---:|
| Консервативная очередь | 0 | 0–50,50 | 0 | 0 … +0,50500 | 50,00000 |
| Очередь с оценкой отмен | 10 | 0–40,50 | +0,10000 | +0,10000 … +0,50500 | 50,10000 |

Покупка десяти долей стоила модели $9,90 и при победе принесла $10,00. Последний столбец включает возврат удержанных $50 и прибыль на доказанном объёме. Каждая дополнительно исполненная доля на выигравшей стороне могла принести $0,01. У консервативной модели подтверждённый объём равен нулю. В шести остальных сценариях заявка на этом рынке не была размещена.

В **[14:00, 14:22) UTC** официально рассчитаны 80 заявок группы на 18 рынках. Все выбранные стороны выиграли. Кроме десяти долей Gamba NO, подтверждённых покупок среди этих заявок не было. К 14:22 рассчитаны 234 заявки на 48 рынках группы. Открыты 66 заявок на 12 других рынках, и у всех до разрыва подтверждено ноль купленных долей. [Разрыв группы](gaps_1245.md)

Команда сверяет индекс выигравшего токена с названиями сторон в Gamma, исход из WebSocket, проводку и денежные границы каждой очереди, а также уникальные рынки группы. Выигравший токен NO — `53869281946286965658122068771272463432940132783560294822386021168523692739295`. Указатели на строки запечатанных файлов отсчитываются с нуля.

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json, sqlite3
from latency.postgame.acle_partial_1254 import CID
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc

start, stop, gap = 1796220000000000000, 1796221320000000000, 1796215532769377000
ws, cat = '01796219820000019000.jsonl.zst', '01796220030014776000.jsonl.zst'
refs = [(ws,56102), (cat,40607), (cat,40608)]
wire, hashes = read_evidence(ROOT, refs)
w,m,s = [wire[k] for k in refs]
token = m['tokens'][m['outcomes'].index('No')]
assert m['closed'] and [r['kind'] for r in (w,m,s)]==['market_resolved','market','settlement']
assert all(r['condition_id']==CID and r['winner_token']==token for r in (w,m,s))
assert token==s['winning_asset_id'] and all(m[k]==s[k] for k in ('closed_ms','source_received_ms','recv_ns'))
assert m['closed_ms']*10**6 < w['recv_ns'] < m['source_received_ms']*10**6 <= s['recv_ns'] < stop
result = dict(winning_token=token, sources=hashes, times=[utc(t) for t in (m['closed_ms']*10**6,w['recv_ns'],m['source_received_ms']*10**6,s['recv_ns'])], accounts={})
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT max(through) FROM segments').fetchone()[0]>=stop
    events = audit_rows(db,CID,stop)
    assert not any(e['kind'] in ('outcome_conflict','payout_revoked') for e in events)
    state = json.loads(db.execute('SELECT body FROM markets WHERE cid=?',(CID,)).fetchone()[0])
    for cell in sorted({e['cell'] for e in events if e['kind']=='placed'}):
        p,g,b = [next(e for e in events if e['cell']==cell and e['kind']==k) for k in ('placed','censored','settled')]
        known, size, price = D(g['body']['known_filled']), D(p['body']['shares']), D(p['body']['price'])
        net, upper = known*(1-price),size*(1-price)
        assert g['at']==gap and p['body']['side']==b['body']['winner']==token
        assert b['at']==s['recv_ns'] and b['segment']==cat and b['body']['closed_ms']==m['closed_ms']
        assert b['body']['uncertain'] and D(b['body']['known_shares'])==known and D(b['body']['known_pnl'])==net
        o=state['orders'][cell]
        if o['settled_ns']==b['at'] and state['winner']==token:
            assert D(o['held_at_payment'])==50 and D(o['possible_fill_upper'])==size
            assert D(o['cash_paid'])==D(o['cash_release_floor'])==50+net
        result['accounts'][cell] = list(map(str,(known,size,net,upper,50+net)))
    orders=list(db.execute("""
        SELECT g.cid,g.cell,g.body->>'$.known_filled',p.body->>'$.side',
               s.at_ns,s.body->>'$.winner'
        FROM audit g JOIN audit p ON p.cid=g.cid AND p.cell=g.cell AND p.kind='placed'
        LEFT JOIN audit s ON s.cid=g.cid AND s.cell=g.cell AND s.kind='settled' AND s.at_ns<?
        WHERE g.kind='censored' AND g.at_ns=?
    """,(stop,gap)))
    assert len(orders)==len({(c,k) for c,k,*_ in orders})==300
    confirmed=[(c,k,D(f),t) for c,k,f,_,t,_ in orders if D(f)>0]
    assert confirmed==[(CID,'5000|0.990|estimated_cancels',D('10'),s['recv_ns'])]
    paid=[c for c,k,f,side,t,winner in orders if t is not None]
    pending=[c for c,k,f,side,t,winner in orders if t is None]
    recent=[c for c,k,f,side,t,winner in orders if t is not None and t>=start]
    assert set(paid).isdisjoint(pending) and all(t is None or side==winner for c,k,f,side,t,winner in orders)
    result['cohort']=[len(recent),len(set(recent)),len(paid),len(set(paid)),len(pending),len(set(pending))]
print(result['times'],result['accounts'],result['cohort'])
print(sha256((json.dumps(result,sort_keys=True,indent=2)+'\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `778296a6964b19bf93270aaf276fdac06331ba1236085beb72873b80bbce7c56`.
