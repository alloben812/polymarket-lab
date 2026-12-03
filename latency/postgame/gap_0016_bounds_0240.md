# После разрыва 00:16 известны победители на 29 из 31 рынков

Срез на 02:40:40.959 UTC 3 декабря охватывает все 202 заявки, открытые при [разрыве записи](gap_20261203_0016.md). По 29 рынкам Gamma подтвердила исход. Выбранная в модели сторона выиграла на каждом из них. На трёх рынках до разрыва была доказана покупка, на остальных 26 — ноль купленных долей. После восстановления записи место в очереди было потеряно. Фактический объём исполнения во время перерыва остаётся неизвестным.

На двух рынках Counter-Strike 2 — ALKA против underw0rld и Los Niños против Ryvask — оставались 12 нерассчитанных заявок с нулём подтверждённых покупок. В каждой модели с банком $1 000 была одна такая заявка, с банком $5 000 — две. Полное исполнение проигравшей заявки по лимиту $0,995 обошлось бы почти в $50. Поэтому знак итогового результата всей группы ещё не установлен.

| Банк | Лимит | Заявок с известным исходом | Ещё ждут исхода | Прибыль по подтверждённым покупкам | Границы результата всей группы, $ |
|---:|---:|---:|---:|---:|---:|
| $1 000 | $0,990 | 18 | 1 | $0,50000 | −49,49500 … +9,59500 |
| $1 000 | $0,995 | 19 | 1 | $0,31945 | −49,67930 … +5,02500 |
| $5 000 | $0,990 | 29 | 2 | $0,50000 | −99,49000 … +15,65500 |
| $5 000 | $0,995 | 29 | 2 | $0,31945 | −99,67805 … +7,78875 |

Каждая строка относится к одному счёту. Для двух вариантов очереди числа совпали. Нижняя граница сохраняет известные покупки на 29 выигравших рынках и допускает полное исполнение с проигрышем на ещё нерассчитанных рынках. Верхняя допускает полное исполнение всех выставленных заявок и победу ещё нерассчитанных сторон. Обе границы учитывают округлённое число долей и нулевую комиссию пассивной покупки в этой модели. Вероятности этих сценариев по записи оценить нельзя. [Расчёт трёх позиций, по которым покупка доказана](vozniak_settlement_0235.md)

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import CELLS
from latency.run import DATA

gap = 1796257006085465000
through = 1796265640959000000
seal = '01796265630001470000.jsonl.zst'
db_path = (DATA / 'postgame/paper.sqlite').as_uri() + '?mode=ro'
by_cell = defaultdict(Counter)
market_states = {}
with transfer_lock(DATA), closing(sqlite3.connect(db_path, uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT through FROM segments WHERE id=?', (seal,)).fetchone()[0] >= through
    cohort = db.execute("SELECT cid,cell,body FROM audit WHERE kind='censored' AND at_ns=? ORDER BY cid,cell", (gap,)).fetchall()
    assert len(cohort) == len({(cid, cell) for cid, cell, _ in cohort}) == 202
    for cid, cell, snapshot in cohort:
        events = [(kind, ns, json.loads(body)) for kind, ns, body in db.execute(
            'SELECT kind,at_ns,body FROM audit WHERE cid=? AND (cell=? OR cell IS NULL) AND at_ns<=? ORDER BY seq',
            (cid, cell, through))]
        assert not any(kind in ('late_official_close', 'payout_revoked', 'outcome_conflict') for kind, _, _ in events)
        order, = [body for kind, _, body in events if kind == 'placed']
        price, size = Decimal(order['price']), Decimal(order['shares'])
        known = Decimal(json.loads(snapshot)['known_filled'])
        fills = [(ns, Decimal(body['fill'])) for kind, ns, body in events if kind == 'eligible_print' and Decimal(body['fill']) > 0]
        assert all(ns <= gap for ns, _ in fills) and sum(q for _, q in fills) == known
        assert 0 <= known <= size
        settled = [body for kind, _, body in events if kind == 'settled']
        if settled:
            payment, = settled
            assert payment['closed_ms'] * 10**6 >= gap
            assert payment['uncertain'] and Decimal(payment['known_shares']) == known
            assert order['side'] == payment['winner']
            status = 'won'
            confirmed = Decimal(payment['known_pnl'])
            assert confirmed == known * (1 - price)
            lower = confirmed
        else:
            assert known == 0
            status = 'open'
            confirmed = 0
            lower = -size * price
        upper = size * (1 - price)
        assert market_states.setdefault(cid, status) == status
        totals = by_cell[cell]
        totals[status] += 1
        totals['confirmed'] += confirmed
        totals['lower'] += lower
        totals['upper'] += upper
    assert set(by_cell) == set(CELLS)
    print('distinct markets', sorted(Counter(market_states.values()).items()))
    print('pending', sorted(cid for cid, state in market_states.items() if state == 'open'))
    for cell in sorted(by_cell):
        t = by_cell[cell]
        print(cell, *(t[key] for key in ('won', 'open', 'confirmed', 'lower', 'upper')))
PY
```

SHA-256 вывода — `9c544d236949cec466a286eb50053d418acece4ad12ae329fd48da4f63e88442`.
