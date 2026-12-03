# Победа Segura принесла по $0,06140 четырём бумажным счетам

3 декабря 2026 года Matthew Segura победил Aleksandar Mitric. В 00:01:20.274931 UTC Mac получил сообщение о публичной продаже **12,28 доли Segura по $0,992 за долю** с биржевой отметкой 00:01:19.923. Сделка прошла сквозь лимит $0,995, и движок засчитал покупку 12,28 доли по своей цене. До заявок по $0,990 эта продажа не дошла. В [разрыв ленты в 00:16](gap_20261203_0016.md) восемь заявок вошли с разными уже известными объёмами.

Официальная карточка указывает время закрытия 02:06:40.003 UTC. Сообщение WebSocket о победителе поступило в 02:07:37.432971, карточка Gamma — в 02:13:49.097, бумажная проводка — в **02:13:49.985472 UTC**.

| Лимит | Подтверждённая покупка и расход | Выплата за известные доли | Неизвестный остаток в долях | Зачислено с возвратом резерва | Пределы прибыли по модели |
|---:|---|---:|---:|---:|---:|
| $0,990 | 0 долей, $0 | $0 | до 50,50 | $50 | $0…$0,50500 |
| $0,995 | 12,28 доли, $12,21860 | $12,28 | до 37,97 | $50,06140 | $0,06140…$0,25125 |

Каждая строка применяется отдельно к четырём комбинациям — банкам $1 000 и $5 000 с консервативной очередью и с оценкой отмен. До официальной проводки в каждой комбинации были удержаны $50. Первая граница прибыли использует доказанный объём, вторая — заполнение всего округлённого размера. Дополнительное исполнение за время пропуска осталось неизвестным. В модели комиссия пассивной заявки равна нулю.

На 02:25:40 UTC среди заявок, затронутых разрывом 00:16, оставались без расчёта **18 заявок на трёх рынках**. Единственный из этих рынков с подтверждённой покупкой — Khrystyna Vozniak, по 1,61 доли в четырёх моделях по $0,995. [Ранее рассчитанная позиция Braswell](braswell_settlement_0135.md)

### Воспроизведение

Команда из корня проекта проверяет три запечатанных файла и восемь отдельных расчётов по журналу до фиксированного времени. В каждой строке после счёта идут купленные доли, расход, выплата за известный объём, остаток с неизвестным исполнением, зачисление с резервом, нижняя и верхняя границы прибыли.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.run import DATA

fill = '01796256060044574000.jsonl.zst'
ws = '01796263650028132000.jsonl.zst'
gamma = '01796264010057267000.jsonl.zst'
ptr = [(fill,11859),(ws,8767),(gamma,22487),(gamma,22488)]
with transfer_lock(DATA):
    rows, sha = read_evidence(ROOT,ptr)
assert sha == {
    fill:'8a94a8b7eac9d018f6b6f5a0234eb1620939c75a545ec8d05b00815550e91590',
    ws:'de3b71436bcf911c416d709d994c42b63f0de24ca7192970b673def44b692030',
    gamma:'e7ab31e1719608a97928134b34355a99a6c593274df139d11ff976f433dd817f'}
trade,wire,market,payment = (rows[p] for p in ptr)
assert [r['kind'] for r in (trade,wire,market,payment)]==['last_trade_price','market_resolved','market','settlement']
cid,winner=market['condition_id'],market['winner_token']
assert all(r['condition_id']==cid for r in (trade,wire,payment)) and market['closed']
assert trade['asset_id']==wire['winner_token']==payment['winner_token']==winner
assert market['outcomes'][market['tokens'].index(winner)]=='Matthew Segura'
assert (trade['side'],D(trade['price']),D(trade['size']))==('SELL',D('.992'),D('12.28'))
print([utc(t) for t in (trade['venue_ms']*10**6,trade['recv_ns'],market['closed_ms']*10**6,
                         wire['recv_ns'],market['source_received_ms']*10**6,payment['recv_ns'])])

db=sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)
db.execute('BEGIN')
gap,end=1796257006085465000,1796264740000000000
assert db.execute('SELECT through FROM segments WHERE id=?',('01796264730002718000.jsonl.zst',)).fetchone()[0]>=end
events=audit_rows(db,cid,end+1)
assert not any(e['kind'] in ('late_official_close','payout_revoked','outcome_conflict') for e in events)
for cell in sorted(CELLS):
    chosen=[e for e in events if e['cell']==cell]
    order,censored,paid=(next(e for e in chosen if e['kind']==k) for k in ('placed','censored','settled'))
    price,limit=map(D,(order['body']['price'],order['body']['shares']))
    assert order['body']['side']==winner==paid['body']['winner']
    assert censored['at']==gap and paid['at']==payment['recv_ns'] and paid['body']['uncertain']
    hits=[e for e in chosen if e['kind']=='eligible_print']
    assert len(hits)==int(price>D(trade['price']))
    assert all((e['segment'],e['body']['row'],e['at'])==(fill,11859,trade['recv_ns']) for e in hits)
    qty=sum((D(e['body']['fill']) for e in hits),D(0))
    assert qty==D(censored['body']['known_filled'])==D(paid['body']['known_shares'])
    pnl=D(paid['body']['known_pnl'])
    assert pnl==qty*(1-price)
    print(cell,qty,qty*price,qty,limit-qty,BUDGET+pnl,pnl,limit*(1-price))
left=db.execute("""SELECT g.cid,g.cell,g.body FROM audit g WHERE g.kind='censored' AND g.at_ns=?
    AND NOT EXISTS (SELECT 1 FROM audit s WHERE s.cid=g.cid AND s.cell=g.cell
    AND s.kind='settled' AND s.at_ns BETWEEN g.at_ns AND ?) ORDER BY g.cid,g.cell""",(gap,end)).fetchall()
known=[(cid,c,D(json.loads(b)['known_filled'])) for cid,c,b in left if D(json.loads(b)['known_filled'])>0]
assert len(known)==4 and all(cid=='0xb4626292332c87f7ee87bac862718575c20f573961f2f94754e824f3ca6586d8' and
                             c.split('|')[1]=='0.995' and q==D('1.61') for cid,c,q in known)
print(len(left),len({cid for cid,_,_ in left}),known)
PY
```

Два запуска дали одинаковый вывод. SHA-256 — `fac3848fc89450a547eea689be95e3b9b6beed4d136ce24b5570e428fa47d287`.
