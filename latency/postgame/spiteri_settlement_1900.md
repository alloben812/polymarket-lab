# Далила Спитери выиграла. Две бумажные модели заработали по $0,25125

Две модели с банком $5 000 и лимитом $0,995 полностью купили по 50,25 доли на Спитери до разрыва спортивной ленты. При официальном расчёте каждая получила $50,25 за доли себестоимостью $49,99875. Ещё $0,00125 остатка первоначального резерва вернулись в 17:22:20.269853 UTC. Итог с учётом обеих проводок — **+$0,25125 на отдельный счёт**. Комиссия пассивной заявки в модели равна нулю. [Исходные сделки и очередь](tennis_fills_1624.md) · [Учёт заявок на границе разрыва](gap_1722.md)

| Банк | Лимит | Модель очереди | Купленные доли, подтверждено–максимум | Возвращено в 17:22, $ | Выплачено при расчёте, $ | Подтверждённая прибыль, $ | Верхняя граница прибыли, $ |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 000 | 0,990 | Консервативная | 0, пропуск по капиталу | 0 | 0 | 0 | 0 |
| 1 000 | 0,990 | С оценкой отмен | 0, пропуск по капиталу | 0 | 0 | 0 | 0 |
| 1 000 | 0,995 | Консервативная | 0, пропуск по капиталу | 0 | 0 | 0 | 0 |
| 1 000 | 0,995 | С оценкой отмен | 0, пропуск по капиталу | 0 | 0 | 0 | 0 |
| 5 000 | 0,990 | Консервативная | 0–50,50 | 0 | 50,00 | 0 | 0,50500 |
| 5 000 | 0,990 | С оценкой отмен | 0–50,50 | 0 | 50,00 | 0 | 0,50500 |
| 5 000 | 0,995 | Консервативная | 50,25–50,25 | 0,00125 | 50,25 | 0,25125 | 0,25125 |
| 5 000 | 0,995 | С оценкой отмен | 50,25–50,25 | 0,00125 | 50,25 | 0,25125 | 0,25125 |

На лимите $0,990 до разрыва исполнений не наблюдалось. Поскольку выбранная сторона выиграла, движок вернул каждой модели все $50 ранее удержанных денег. Если во время потери очереди успела исполниться вся заявка, её прибыль составила бы 50,50 × ($1 − $0,990) = $0,505. Какой объём действительно был исполнен, лента установить не позволяет.

Gamma указала время закрытия матча Спитери — София Шапатава **18:54:18.442 UTC**. WebSocket передал победивший токен в **18:55:12.138654** по часам приёма Mac. Прямая карточка Gamma с именем победительницы, выигравшим токеном и временем закрытия получена в **18:57:33.402**. Проводка бумажного движка датирована **18:57:34.538554**. Исходная строка WebSocket — 23660 в `01796237700028445000.jsonl.zst`, карточка и расчёт — строки 4213 и 4214 в `01796237850018702000.jsonl.zst`. Нумерация с нуля.

В группу из **276 заявок с неопределённым исполнением** на 53 рынках вошли только две заявки Спитери по $0,990. Полные покупки той же стороны по $0,995 были учтены отдельно. На отсечке **19:00:00 UTC** официального исхода ожидали **70 из 276 заявок на 14 из 53 рынков**. В каждой из двух моделей очереди осталось 3 заявки на счёте $1 000 с лимитом 0,990, 4 с лимитом 0,995 и по 14 на двух счетах $5 000. Известный исход Спитери снимает резерв по 0,990, но сохраняет неопределённость ранее купленного объёма.


### Проверка

Из корня проекта команда проверяет исход по WebSocket и Gamma, обе публичные сделки в запечатанных файлах, лимиты и четыре проводки по Спитери. Остаток группы рассчитывается по журналу SQLite до 19:00 UTC. SHA-256 вывода — `6a596f8695e1f11f78392f43dae485ab42a910e3216e52b24ecf7d06c94e84a1`.

```sh
set -o pipefail
latency/.venv/bin/python - <<'PY' | shasum -a 256
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.postgame.engine import BUDGET, CELLS
from latency.postgame.settlements_1036 import confirmed_shares

cid = '0x51ee25f03c3efa884711d926e9b101c9cfed70b29b62c6f826f8719357d53977'
gap, stop = 1796232140269853000, 1796238000000000000
ws_ref = ('01796237700028445000.jsonl.zst', 23660)
market_ref = ('01796237850018702000.jsonl.zst', 4213)
pay_ref = (market_ref[0], 4214)
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT max(through) FROM segments').fetchone()[0] >= stop
    events = audit_rows(db, cid, stop)
    assert not {r['kind'] for r in events} & {'payout_revoked', 'outcome_conflict', 'late_official_close'}
    print_refs = {(r['segment'], r['body']['row']) for r in events if r['kind']=='eligible_print'}
    assert len(print_refs)==2
    with transfer_lock(DATA):
        wire, hashes = read_evidence(ROOT, [ws_ref, market_ref, pay_ref, *sorted(print_refs)])
    ws, market, payout = (wire[k] for k in (ws_ref, market_ref, pay_ref))
    assert (ws['kind'],market['kind'],payout['kind']) == ('market_resolved','market','settlement')
    assert market['closed'] and all(row['condition_id']==cid for row in (ws,market,payout))
    winner = market['winner_token']
    assert winner == ws['winner_token'] == payout['winner_token']
    assert market['outcomes'][market['tokens'].index(winner)] == 'Dalila Spiteri'
    assert market['closed_ms'] == payout['closed_ms'] and market['source_received_ms'] == payout['source_received_ms']
    print('UTC official, WS, Gamma, paper', utc(market['closed_ms']*10**6), utc(ws['recv_ns']),
          utc(market['source_received_ms']*10**6), utc(payout['recv_ns']))
    print('source SHA-256', sorted(hashes.items()))
    orders_now = json.loads(db.execute("SELECT body FROM markets WHERE cid=?", (cid,)).fetchone()[0])['orders']
    for cell in sorted(CELLS):
        ev = {r['kind']:r for r in events if r['cell']==cell and r['kind']!='eligible_print'}
        if 'not_placed' in ev:
            assert set(ev)=={'not_placed'} and ev['not_placed']['body']['reason']=='capital'
            print(cell, 'capital', 0, 0, 0, 0)
            continue
        order = ev['placed']
        price, size = map(D, (order['body']['price'], order['body']['shares']))
        prints = [r for r in events if r['cell']==cell and r['kind']=='eligible_print']
        known = confirmed_shares(prints, wire, market, order, gap)
        s = ev['settled']
        assert s['at']==payout['recv_ns'] and s['body']['winner']==order['body']['side']==winner
        assert D(s['body']['known_shares'])==known and D(s['body']['known_pnl'])==known*(1-price)
        if 'order_end' in ev:
            e = ev['order_end']
            assert e['at']==gap and e['body']['reason']=='fully_filled_before_gap'
            assert size==known==D(e['body']['filled']) and not s['body']['uncertain']
            returned = D(e['body']['released'])
            assert returned==BUDGET-price*size
        else:
            e = ev['censored']
            assert e['at']==gap and e['body']['reason']=='no_receipts' and known==D(e['body']['known_filled'])==0
            assert s['body']['uncertain'] and size*price<=BUDGET<(size+D('.01'))*price
            returned = D(0)
        pnl = D(s['body']['known_pnl'])
        paid_now = BUDGET - returned + pnl
        ledger = orders_now[cell]
        if ledger['settled_ns'] == s['at']:
            assert D(ledger['cash_paid']) == paid_now and D(ledger['held_at_payment']) == BUDGET-returned
            assert D(ledger['possible_fill_upper']) == size
        print(cell, e['kind'], returned, paid_now, pnl, size*(1-price))
    cohort = db.execute("""SELECT g.cid,g.cell,EXISTS (SELECT 1 FROM audit s WHERE s.kind='settled'
       AND s.cid=g.cid AND s.cell=g.cell AND s.at_ns>=g.at_ns AND s.at_ns<?)
       FROM audit g WHERE g.kind='censored' AND g.at_ns=?""",(stop,gap)).fetchall()
    pending = [(c,cell) for c,cell,has_winner in cohort if not has_winner]
    assert len(cohort)==len({(c,k) for c,k,_ in cohort})==276
    print('cohort orders/markets, pending orders/markets',len(cohort),len({c for c,_,_ in cohort}),
          len(pending),len({c for c,_ in pending}), sorted(Counter(k for _,k in pending).items()))
PY
```
