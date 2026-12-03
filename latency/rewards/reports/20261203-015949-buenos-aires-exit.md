# Буэнос-Айрес через два часа: $0 при продаже по видимому спросу до комиссии

После покупки 20 NO по $0,54 прошло два часа в **01:59:49 UTC 3 декабря**. В двух ближайших прямых стаканах по сторонам этой отметки покупатели предлагали $0,54 за 896,50 NO. На бумажной позиции результат возможной продажи до комиссии равен **$0**. Формальная переоценка по середине стакана дала **+$0,10**. Бумажная позиция оставалась открытой. [Исходная покупка](20261202-2300-pool.md) · [Проверка через один час](20261203-005949-buenos-aires-exit.md)

| Запрос с Mac, UTC | Ответ на Mac, UTC | Разница с двухчасовой отметкой | Метка книги площадки, UTC | Прямой bid / ask NO |
|---|---|---:|---|---:|
| 01:59:30.270 | 01:59:30.516 | −18,484 с | 01:59:28.042 | $0,54 / $0,55 |
| 02:00:10.074 | 02:00:10.309 | +21,309 с | 02:00:06.848 | $0,54 / $0,55 |

Отдельного снимка ровно в 01:59:49 не было. В моменты обоих снимков по лучшему спросу можно было продать 20 модельных долей за $10,80. Если ограничить исходную покупку размером встречной публичной сделки, верхняя оценка составит 18,91 доли с себестоимостью и валовой выручкой $10,2114. Ставка комиссии продажи в сохранённых карточках этого рынка не указана, поэтому результат после комиссии неизвестен.

Бумажный движок округляет срок переоценки вверх до границы минуты. В 02:00 он зафиксировал последнюю доступную к этому моменту книгу от 01:59:30.516. Середина YES составила $0,455, соответствующая цена NO — $0,545. На 20 долях это дало модельную переоценку на $0,10. В прямом стакане спрос по этой цене отсутствовал. [Правило переоценки](../quoter_engine.py)

<details>
<summary>Проверка по бумажному реестру и запечатанным минутам</summary>

Команда фиксирует исходную сделку, оба размера позиции, переоценку по расписанию, хеши пяти минут, ближайшие прямые книги и сведения о тарифе из пяти карточек именно этого рынка. SHA-256 вывода — `8e2883e7fdbbb453b5920761555a429b5d822a692505279fd9dbe2ea41ffb9ab`.

```sh
nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
import sqlite3

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.capture import records
from latency.rewards.exit_depth import sweep
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_sample
from latency.rewards.quoter_receipt import HOME, unpack
from pmlab.fees import market_rate

cid = '0x02632dd220537cea7e13909d1e65a45420000b00000000000000000000000600'
fill_minute = 29937599
def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec='milliseconds')

with closing(sqlite3.connect((HOME / 'paper.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
    db.execute('BEGIN')
    dec, = db.execute('SELECT payload FROM decisions WHERE minute=?', (fill_minute,)).fetchone()
    card = next(x for x in unpack(dec)['rows'] if x['cid'] == cid)
    yes, no = card['tokens']
    rec, = db.execute('SELECT records FROM accounted WHERE minute=?', (fill_minute,)).fetchone()
    fill, = [x for x in unpack(rec) if x['cid'] == cid and x['kind'] == 'fill' and x['model'] == 'P']
    marks, = db.execute('SELECT records FROM accounted WHERE minute=?', (29937720,)).fetchone()
    mark, = [x for x in unpack(marks) if x['kind'] == 'markout' and x['model'] == 'P'
             and x['cid'] == cid and x['fill_id'] == fill['fill_id'] and x['horizon_min'] == 120]
assert fill['maker_fee_usd'] == 0 and fill['outcome'] == 1
trade, = [p for p in print_receipt(HOME.parent, fill_minute)['rewarded_prints']
          if p == [fill['ts_ms'] // 1000, cid, yes, 'BUY', fill['observed_print_price'], fill['print_size']]]
cutoff = fill['ts_ms'] + 120 * 60_000
print('purchase', utc(fill['ts_ms']), fill['price'], fill['size'], trade[-1])
print('target', utc(cutoff), 'paper', mark)
books, rates = [], []
with transfer_lock(DATA):
    for minute in range(29937717, 29937722):
        probe = read_sample(HOME, minute).get(cid)
        if probe:
            books.append((probe['book_ms'], probe['sent_ms'], 'probe', probe['no_book']))
        path = HOME.parent / 'minutes' / f'{minute}.jsonl.zst'
        seal = json.loads((HOME.parent / 'slots' / f'{minute}.json').read_bytes())
        assert path.stat().st_size == seal['bytes']
        with records(path) as packets:
            for pkt in packets:
                if pkt['type'] == 'books':
                    books.extend((pkt['received_ms'], pkt['sent_ms'], 'sweep', b)
                                 for b in pkt['books'] if b['asset_id'] == no)
                if pkt['type'] in ('gamma', 'fallback'):
                    rates.extend(market_rate(m) for m in pkt['markets'] if m.get('conditionId') == cid)
                if pkt['type'] == 'end':
                    assert pkt['finished_ms'] == seal['finished_ms']
        print('source', minute, sha256(path.read_bytes()).hexdigest())
print('fee observations', Counter(rates))
known = {r for r in rates if r is not None}
rate = known.pop() if len(known) == 1 else None
for before in (True, False):
    side = [r for r in books if (r[0] <= cutoff) == before]
    if not side:
        print('missing', 'before' if before else 'after')
        continue
    recv, sent, source, book = (max if before else min)(side, key=lambda r: r[0])
    assert book['market'] == cid and book['asset_id'] == no
    bid, size = max((float(p),float(n)) for p,n in book['bids'])
    ask = min(float(p) for p,n in book['asks'])
    assert bid < ask and sent <= recv
    print('book', source, utc(sent), utc(recv), recv - cutoff, utc(int(book['timestamp'])), book['hash'], bid, size, ask)
    for qty in (fill['size'], trade[-1]):
        v = sweep(book, qty, rate)
        assert v['status'] == 'complete'
        print('sale', qty, v['depth_used'], round(v['priced_gross_proceeds_usd'], 6),
              round(v['priced_gross_proceeds_usd'] - fill['price'] * qty, 6), v['priced_taker_fee_usd'])
PY
```

</details>
