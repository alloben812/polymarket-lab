# Возняк выиграла. Все три теннисные позиции с покупками до разрыва 00:16 рассчитаны

Победа Khrystyna Vozniak над Kira Matushkina принесла по **$0,00805** четырём бумажным счетам с лимитом $0,995. Официальное время закрытия рынка — 3 декабря 02:28:33.046 UTC. Mac получил исход по WebSocket в 02:29:30.079735 и карточку Gamma в 02:35:43.515. Движок провёл расчёт в **02:35:44.582854 UTC**.

Публичная продажа 1,61 доли Возняк по $0,990 была датирована 2 декабря 23:44:38.923 UTC и получена в 23:44:39.174032. Заявки по $0,995 купили 1,61 доли по своей цене, расход $1,60195, выплата $1,61. При цене $0,990 и банке $5 000 перед заявкой находились 3 137,54 доли в обеих моделях очереди, поэтому подтверждённое исполнение равно нулю. При том же лимите банку $1 000 в момент сигнала не хватило свободных $50 даже на постановку заявки.

| Сценарий | Прибыль по Возняк, известная и верхняя границы | Возвращено в свободные деньги по Возняк, с резервом |
|---|---:|---:|
| Оба банка, $0,995, каждая очередь | $0,00805 … $0,25125 | $50,00805 |
| $5 000, $0,990, каждая очередь | $0 … $0,50500 | $50 |
| $1 000, $0,990, каждая очередь | $0 … $0 | $0 |

### Три рынка с покупками до разрыва

Победили все три выбранных теннисиста — [Braswell](braswell_settlement_0135.md), [Segura](segura_settlement_0213.md) и Возняк. В таблице каждому счету соответствует отдельная строка. Верхняя граница предполагает заполнение всех выставленных заявок до их округлённого размера. Модель удерживала $50 на выставленную заявку до расчёта и учитывает нулевую комиссию для пассивной покупки.

| Банк | Лимит | Очередь | Выставлено из трёх | Известные доли | Расход, $ | Подтверждённая прибыль, $ | Верхняя граница прибыли, $ |
|---:|---:|---|---:|---:|---:|---:|---:|
| $1 000 | $0,990 | Консервативная | 2 | 50 | 49,50 | 0,50000 | 1,01000 |
| $1 000 | $0,990 | С оценкой отмен | 2 | 50 | 49,50 | 0,50000 | 1,01000 |
| $1 000 | $0,995 | Консервативная | 3 | 63,89 | 63,57055 | 0,31945 | 0,75375 |
| $1 000 | $0,995 | С оценкой отмен | 3 | 63,89 | 63,57055 | 0,31945 | 0,75375 |
| $5 000 | $0,990 | Консервативная | 3 | 50 | 49,50 | 0,50000 | 1,51500 |
| $5 000 | $0,990 | С оценкой отмен | 3 | 50 | 49,50 | 0,50000 | 1,51500 |
| $5 000 | $0,995 | Консервативная | 3 | 63,89 | 63,57055 | 0,31945 | 0,75375 |
| $5 000 | $0,995 | С оценкой отмен | 3 | 63,89 | 63,57055 | 0,31945 | 0,75375 |

Из остальных рынков группы на 02:40:40 UTC ещё ожидали официального расчёта 12 заявок на двух рынках. До разрыва запись показала по ним нулевые исполнения. Дополнительные покупки за время разрыва неизвестны. Их возможный денежный результат в таблицу не включён.

### Воспроизведение

Команда из корня проекта сверяет публичную сделку и оба источника исхода Возняк с запечатанными строками. Затем она находит по архивному журналу все рынки, где были подтверждены покупки к началу разрыва, и выводит по каждому счёту отдельный результат.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.run import DATA

f,w,g='01796255070024380000.jsonl.zst','01796264970002115000.jsonl.zst','01796265330055421000.jsonl.zst'
ptr=[(f,4247),(w,142),(g,5494),(g,5495)]
with transfer_lock(DATA):
    rows,hashes=read_evidence(ROOT,ptr)
assert hashes=={f:'9dfea9851afb71148779c41e042f42db1fecd194e84476004bd78347e3a9e752',
               w:'a35c81d57d9e5f72d7d88de75a9513c874e39adb90f3c9a3504c355738ab0108',
               g:'db9d41b560b4e2a22bf8bbf0c0062c5eba2222bda322109b2cd03539e3137044'}
trade,wire,card,payment=(rows[p] for p in ptr)
vozniak,token=card['condition_id'],card['winner_token']
assert [r['kind'] for r in (trade,wire,card,payment)]==['last_trade_price','market_resolved','market','settlement']
assert all(r['condition_id']==vozniak for r in (trade,wire,payment)) and card['closed']
assert token==wire['winner_token']==payment['winner_token']==trade['asset_id']
assert card['outcomes'][card['tokens'].index(token)]=='Khrystyna Vozniak'
assert (trade['side'],D(trade['price']),D(trade['size']))==('SELL',D('0.99'),D('1.61'))
print([utc(t) for t in (trade['venue_ms']*10**6,trade['recv_ns'],card['closed_ms']*10**6,
                        wire['recv_ns'],card['source_received_ms']*10**6,payment['recv_ns'])])
gap,end=1796257006085465000,1796265640000000000
db=sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)
db.execute('BEGIN')
assert db.execute('SELECT through FROM segments WHERE id=?',('01796265630001470000.jsonl.zst',)).fetchone()[0]>=end
ids=[r[0] for r in db.execute("""SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns=?
    AND CAST(json_extract(body,'$.known_filled') AS REAL)>0 ORDER BY cid""",(gap,))]
assert len(ids)==3 and vozniak in ids
events={cid:audit_rows(db,cid,end+1) for cid in ids}
for history in events.values():
    assert not any(r['kind'] in ('payout_revoked','late_official_close','outcome_conflict') for r in history)
for cell in sorted(CELLS):
    total=[D(0)]*5
    for cid in ids:
        actions={r['kind']:r for r in events[cid] if r['cell']==cell and r['kind']!='eligible_print'}
        if 'not_placed' in actions:
            assert cid==vozniak and cell.startswith('1000|0.990|') and actions['not_placed']['body']['reason']=='capital'
            assert 'placed' not in actions and 'settled' not in actions
            continue
        order,paid=actions['placed']['body'],actions['settled']['body']
        receipt=actions['censored']
        price,size=map(D,(order['price'],order['shares']))
        qty,pnl=map(D,(paid['known_shares'],paid['known_pnl']))
        assert actions['placed']['at']<receipt['at']==gap<actions['settled']['at']<=end
        assert qty==D(receipt['body']['known_filled']) and order['side']==paid['winner']
        assert paid['uncertain'] and pnl==qty*(1-price)
        if cid==vozniak:
            hit,=[r for r in events[cid] if r['cell']==cell and r['kind']=='eligible_print']
            assert (hit['segment'],hit['body']['row'],hit['at'])==(f,4247,trade['recv_ns'])
            assert actions['settled']['at']==payment['recv_ns'] and paid['winner']==token
            assert D(hit['body']['fill'])==qty and D(hit['body']['ahead_before'])==(D('3137.54') if price==D('.990') else 0)
            print('Vozniak',cell,qty,qty*price,pnl,size*(1-price),BUDGET+pnl)
        total=[a+b for a,b in zip(total,(1,qty,qty*price,pnl,size*(1-price)))]
    print('three markets',cell,*total)
left=db.execute("""SELECT g.cid,g.body FROM audit g WHERE g.kind='censored' AND g.at_ns=?
    AND NOT EXISTS (SELECT 1 FROM audit s WHERE s.cid=g.cid AND s.cell=g.cell
    AND s.kind='settled' AND s.at_ns BETWEEN g.at_ns AND ?)""",(gap,end)).fetchall()
assert all(D(json.loads(b)['known_filled'])==0 for _,b in left)
print('pending',len(left),len({cid for cid,_ in left}))
PY
```

Два запуска дали побайтово одинаковый вывод. SHA-256 — `72a944f88e6c08b1296aa0c5ad245df4b49033b5da395cc69c16fa58c818b3b1`.
