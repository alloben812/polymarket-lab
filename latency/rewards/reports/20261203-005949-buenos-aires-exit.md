# Через час после покупки NO в Буэнос-Айресе видимый спрос покрывал себестоимость до комиссии

Счёт А/P записал покупку 20 NO по $0,54 в 23:59:49 UTC 2 декабря на максимум температуры 30 °C 4 декабря. На часовой отметке **00:59:49 UTC** отдельного снимка нет. В двух ближайших прямых стаканах NO до и после этой отметки покупатели предлагали **$0,54** с запасом объёма для обеих оценок. Это позволяло продать по цене входа до комиссии в моменты снимков. [Исходная покупка и публичная сделка](20261202-2300-pool.md)

| Источник | Запрос с Mac, UTC | Ответ на Mac, UTC | Разница с часовой отметкой | Время книги площадки, UTC | Объём по $0,54 |
|---|---|---|---:|---|---:|
| Адресная проба | 00:59:29.156 | 00:59:29.217 | −19,783 с | 00:59:23.564 | 1 055,70 NO |
| Общий обход стаканов | 01:00:13.809 | 01:00:14.027 | +25,027 с | 01:00:10.741 | 815,70 NO |

| Объём | Себестоимость | Валовая выручка при продаже по спросу | Валовый результат |
|---|---:|---:|---:|
| 20 NO на бумажном счёте А/P | $10,80 | $10,80 | $0 |
| 18,91 NO — верхняя граница по размеру исходной сделки | $10,2114 | $10,2114 | $0 |

Вторая строка предполагает, что весь подтверждающий принт достался нашей заявке. Место в реальной очереди неизвестно. Входная комиссия бумажной заявки равна $0. В сохранённых карточках именно этого рынка на границе часа отсутствуют `feesEnabled` и `feeSchedule`, поэтому чистая выручка и результат после возможной комиссии продажи неизвестны. Это оценка возможного выхода по показанному объёму. Продажа в журнале этим расчётом не проводится.

### Воспроизведение

Команда сверяет исходную проводку и соответствующий принт, идентификатор NO, фактические времена адресной пробы и полной выгрузки. Для каждого размера проходит прямые уровни спроса с помощью `exit_depth.sweep`. Расчёт использует два запечатанных минутных файла.

```sh
latency/.venv/bin/python - <<'PY'
import json, sqlite3
from hashlib import sha256
from latency.book_gate.part_b_net import transfer_lock
from latency.rewards.capture import records
from latency.rewards.exit_depth import sweep
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_sample
from latency.rewards.quoter_receipt import HOME, unpack
from latency.run import DATA
from pmlab.fees import market_rate

tick=29937599
cid='0x02632dd220537cea7e13909d1e65a45420000b00000000000000000000000600'
db=sqlite3.connect((HOME/'paper.sqlite').as_uri()+'?mode=ro',uri=True)
decision, = db.execute('SELECT payload FROM decisions WHERE minute=?',(tick,)).fetchone()
m=next(x for x in unpack(decision)['rows'] if x['cid']==cid)
yes,no=m['tokens']
entry, = db.execute('SELECT records FROM accounted WHERE minute=?',(tick,)).fetchone()
f, = [x for x in unpack(entry) if x['kind']=='fill' and x['model']=='P' and x['cid']==cid]
assert (f['outcome'],f['size'],f['price'],f['maker_fee_usd'])==(1,20,0.54,0)
sec,c,asset,side,price,qty = next(p for p in print_receipt(HOME.parent,tick)['rewarded_prints']
                                  if p[:4]==[f['ts_ms']//1000,cid,yes,'BUY'] and p[4:]==[0.47,f['print_size']])
assert qty==18.91
cut=f['ts_ms']+3600000
books=[]
gamma=[]
with transfer_lock(DATA):
    for t in (29937659,29937660):
        probe=read_sample(HOME,t).get(cid)
        if probe: books.append((probe['book_ms'],probe['sent_ms'],'probe',probe['no_book']))
        path=HOME.parent/'minutes'/f'{t}.jsonl.zst'
        seal=json.loads((HOME.parent/'slots'/f'{t}.json').read_bytes())
        assert path.stat().st_size==seal['bytes']
        with records(path) as packets:
            for r in packets:
                if r['type']=='books':
                    books.extend((r['received_ms'],r['sent_ms'],'sweep',b) for b in r['books'] if b['asset_id']==no)
                if r['type'] in ('gamma','fallback'):
                    gamma.extend((r['received_ms'],m) for m in r['markets'] if m.get('conditionId')==cid)
                if r['type']=='end': assert r['finished_ms']==seal['finished_ms']
        print('archive',t,sha256(path.read_bytes()).hexdigest())
assert len(gamma)==2 and all(market_rate(m) is None for _,m in gamma)
print('market_fee',[(t,m.get('feesEnabled'),m.get('feeSchedule')) for t,m in gamma])
assert not any(t==cut for t,_,_,_ in books)
for t,s,source,b in (max(x for x in books if x[0]<cut),min(x for x in books if x[0]>cut)):
    assert b['asset_id']==no and b['market']==cid
    best=max((float(p),float(n)) for p,n in b['bids'])
    print(source,s,t,t-cut,b['timestamp'],b['hash'],best)
    for size in (f['size'],qty):
        v=sweep(b,size,None)
        assert v['status']=='complete' and v['depth_used']==[{'price':0.54,'shares':size}]
        print(size,round(v['priced_gross_proceeds_usd'],4),round(v['priced_gross_proceeds_usd']-size*f['price'],4))
PY
```

SHA-256 результата — `2fdcae762f4da512ad780614939e4a58046a83acae8526f48fce932e7fd6ed6e`.
