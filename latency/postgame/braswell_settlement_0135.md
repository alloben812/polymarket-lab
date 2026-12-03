# Исход Braswell вернул резерв и прибыль по 50 купленным долям

3 декабря 2026 года официальная карточка матча Joshua Peck — Micah Braswell указала победителем Braswell и временем закрытия 01:33:35.200 UTC. Mac получил сообщение WebSocket о победителе в 01:34:32.024761, карточку Gamma в 01:35:49.794. В 01:35:50.811719 движок рассчитал восемь альтернативных бумажных заявок из группы [разрыва 00:16](gap_20261203_0016.md).

Известные 50 долей восходят к одной публичной покупке 50 долей соперника за $0,019. Лента указала время сделки 2 декабря 23:23:41.616 UTC, Mac принял её в 23:23:43.093536. Эквивалентная продажа Braswell за $0,981 прошла сквозь обе цены заявки. Модель заплатила свою лимитную цену. Денежные результаты приведены для **одного** счёта. Каждый ряд применим отдельно к банкам $1 000 и $5 000 и к каждой из двух моделей очереди.

| Лимит | Подтверждённая покупка, расход | Выплата за известные доли | Известная прибыль | Зачислено на счёт с высвобождением резерва | Дополнительные доли с неизвестным исполнением | Потолок всей прибыли |
|---:|---:|---:|---:|---:|---:|---:|
| $0,990 | 50 за $49,50 | $50 | $0,50 | $50,50 | до 0,50 | $0,50500 |
| $0,995 | 50 за $49,75 | $50 | $0,25 | $50,25 | до 0,25 | $0,25125 |

До расчёта движок удерживал исходный резерв $50. Верхние суммы относятся к случаю заполнения всего округлённого размера заявки. Объём сверх 50 долей остался неизвестен из-за пропуска ленты. В модели комиссия за пассивное исполнение равна нулю.

На 01:40:40 UTC из всей группы оставались без официального расчёта **74 заявки на 12 рынках**. Среди них подтверждённые покупки остаются у Matthew Segura (по 12,28 доли в четырёх моделях) и Khrystyna Vozniak (по 1,61 в тех же четырёх моделях).

### Воспроизведение

Команда из корня проекта проверяет SHA-256 и номера исходных записей публичной сделки, официального исхода в обоих каналах и проводки. Затем сверяет выбранную сторону, лимиты и объём, цензурирование и расчёт по восьми независимым счетам из журнала до отсечки.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.run import DATA

fill_seg = '01796253810010698000.jsonl.zst'
ws_seg = '01796261670013216000.jsonl.zst'
gamma_seg = '01796261730670235000.jsonl.zst'
pointers = [(fill_seg,19871), (ws_seg,554), (gamma_seg,10105), (gamma_seg,10106)]
with transfer_lock(DATA):
    rows, digests = read_evidence(ROOT, pointers)
assert digests == {
    fill_seg:'3ed2c98a555ff203213244fde1a3fc85f6c8fa2f41e9b33c254a59d3d08a0115',
    ws_seg:'eee049cd5cd5d1a4a074d497944a0635206a4089aeb46ab400e898a362b4ebee',
    gamma_seg:'536396ddf964d10955facf9aa6e9b7faf7703567da6cf7ff00070524130674e8'}
trade, ws, card, paid = (rows[p] for p in pointers)
cid, winner = card['condition_id'], card['winner_token']
assert [r['kind'] for r in (trade,ws,card,paid)] == ['last_trade_price','market_resolved','market','settlement']
assert all(r['condition_id']==cid for r in (trade,ws,paid))
assert winner == ws['winner_token'] == paid['winner_token'] and card['closed']
assert card['outcomes'][card['tokens'].index(winner)]=='Micah Braswell'
assert card['outcomes'][card['tokens'].index(trade['asset_id'])]=='Joshua Peck'
assert (trade['side'],D(trade['size']),D(trade['price']))==('BUY',50,D('.019'))
print([utc(t) for t in (trade['recv_ns'],card['closed_ms']*10**6,ws['recv_ns'],
                         card['source_received_ms']*10**6,paid['recv_ns'])])
end, gap = 1796262040000000000, 1796257006085465000
db=sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)
db.execute('BEGIN')
assert db.execute('SELECT max(through) FROM segments').fetchone()[0]>=end
events=audit_rows(db,cid,end+1)
assert not any(e['kind'] in ('late_official_close','payout_revoked','outcome_conflict') for e in events)
for cell in sorted(CELLS):
    def one(kind):
        (event,)=(e for e in events if e['kind']==kind and e['cell']==cell)
        return event
    order, fill, censored, settled = map(one,['placed','eligible_print','censored','settled'])
    price, limit = map(D,(order['body']['price'],order['body']['shares']))
    details=settled['body']
    assert order['body']['side']==winner==details['winner']
    assert (fill['segment'],fill['body']['row'],fill['at'])==(fill_seg,19871,trade['recv_ns'])
    assert fill['at']<censored['at']==gap and settled['at']==paid['recv_ns']
    known=D(details['known_shares'])
    assert known==D(fill['body']['fill'])==D(censored['body']['known_filled'])==50
    profit=D(details['known_pnl'])
    assert profit==known*(1-price) and details['uncertain']
    print(cell, known*price, known, profit, BUDGET+profit, limit-known, limit*(1-price))

left=db.execute("""SELECT g.cid,g.body FROM audit g WHERE g.kind='censored' AND g.at_ns=?
    AND NOT EXISTS (SELECT 1 FROM audit s WHERE s.cid=g.cid AND s.cell=g.cell
      AND s.kind='settled' AND s.at_ns BETWEEN g.at_ns AND ?)""",(gap,end)).fetchall()
print(len(left),len({cid for cid,_ in left}),sorted(D(json.loads(b)['known_filled'])
      for _,b in left if D(json.loads(b)['known_filled'])>0))
PY
```

SHA-256 вывода — `2c34266a658e070aa65544bde5d218be428ef786cd4ad701f72d10966f579a4c`.
