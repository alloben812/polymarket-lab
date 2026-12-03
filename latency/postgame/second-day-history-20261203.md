# Спортивные заявки по $50. Первые 48 часов и исторический ориентир

При банке $5 000 и цене $0,995 консервативная модель за 48 часов получила **−$39,07145** по рассчитанным позициям с известным исполнением. Средняя ставка по исторической выборке давала ориентир **+$13,342** за тот же срок. Во вторые сутки 23 выигрышных расчёта дали $4,98465. Одна проигравшая покупка NO на победу «Челси» стоила $49,99875. На счёте $1 000 с той же ценой за двое суток получилось **+$4,96250** при ориентире **+$7,082**. Обе модели с таким банком пропустили убыточную заявку из-за нехватки свободных денег. [Разбор проигрыша](first_confirmed_loss_2149.md)

| Банк, $ | Цена, $ | Модель очереди | История T2 за сутки, $ | День 1, $ | День 2, $ | Всего за 48 ч, $ | Ориентир T2 за 48 ч, $ |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 000 | 0,990 | Только сделки | 3,662 | 1,02630 | 2,61150 | 3,63780 | 7,324 |
| 1 000 | 0,990 | С учётом отмен | 3,662 | 2,03630 | 4,77290 | 6,80920 | 7,324 |
| 1 000 | 0,995 | Только сделки | 3,541 | 2,51535 | 2,44715 | 4,96250 | 7,082 |
| 1 000 | 0,995 | С учётом отмен | 3,541 | 2,51535 | 2,44715 | 4,96250 | 7,082 |
| 5 000 | 0,990 | Только сделки | 5,105 | 3,05170 | 4,10870 | 7,16040 | 10,210 |
| 5 000 | 0,990 | С учётом отмен | 5,105 | 4,42170 | 8,39010 | 12,81180 | 10,210 |
| 5 000 | 0,995 | Только сделки | 6,671 | 5,94265 | −45,01410 | −39,07145 | 13,342 |
| 5 000 | 0,995 | С учётом отмен | 6,671 | 6,19390 | −44,76285 | −38,56895 | 13,342 |

В семи из восьми сочетаний известный результат первых двух суток ниже исторического ориентира. Ориентир получен удвоением суточного среднего из таблицы 1 исходного исследования за 125 часов. В четырёх выбранных строках таблицы на исторической выборке было ноль проигравших исполнений. Две модели очереди используют одни и те же цены, сделки и логические рынки. Суммы по строкам складывать нельзя. [Исторический замер T2](https://github.com/alloben812/polymarket-lab/blob/2887a88b748555029a471f8e8a04811bbd745026/studies/gaps/round3/r02_sports_postgame_bid/add1/results_add1.md)

Сутки разделены в 03:14:01.531592 UTC по времени получения расчёта на Mac. Учитываются только подтверждённые модельные доли, рассчитанные до границы. Пассивная комиссия по протоколу равна нулю. После разрывов ленты дополнительный объём исполнения остаётся неизвестным. К концу вторых суток на всех восьми счетах ещё были позиции в ожидании исхода. Недельная проверка продолжается до 8 декабря. [Первые сутки](first-day-20261202.md) · [Вторые сутки, остатки и покрытие](second-day-20261203.md)

<details>
<summary>Независимый пересчёт дневных сумм из записей расчётов и сверка с обеими суточными сводками</summary>

Из корня клона. Для воспроизведения нужны местный запечатанный архив и зафиксированный коммит исторического замера.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from pathlib import Path
import json
import sqlite3
import subprocess

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.day_window import FIRST, START, END
from latency.postgame.engine import CELLS
from latency.run import DATA

reports = Path('latency/postgame')
first = json.loads((reports / 'first-day-20261202.json').read_bytes())
second = json.loads((reports / 'second-day-20261203.json').read_bytes())
assert second['elapsed_window_complete'] and second['end_exclusive_ns'] == END
seal = second['ledger_through_segment']
ref = '2887a88b748555029a471f8e8a04811bbd745026'
study = 'studies/gaps/round3/r02_sports_postgame_bid/add1/results_add1.md'
history = subprocess.check_output(['git', 'show', f'{ref}:{study}'], text=True)
table = history.split('## Table 1.', 1)[1].split('## Table 2.', 1)[0]
targets = {}
for line in table.splitlines():
    fields = [field.strip() for field in line.strip('|').split('|')]
    if fields[:2] not in (['1000', '50'], ['5000', '50']) or fields[2] not in ('0.990', '0.995'):
        continue
    targets[fields[0], fields[2]] = Decimal(fields[3])
assert len(targets) == 4
daily = defaultdict(Counter)
losses = defaultdict(list)
db_file = DATA / 'postgame/paper.sqlite'
with transfer_lock(DATA), closing(sqlite3.connect(db_file.as_uri() + '?mode=ro', uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT through FROM segments WHERE id=?', (seal,)).fetchone()[0] >= END
    assert not db.execute("SELECT 1 FROM audit WHERE kind IN ('outcome_conflict','payout_revoked') AND at_ns<? AND segment<=? LIMIT 1", (END, seal)).fetchone()
    seen = set()
    for ns, cell, cid, raw in db.execute(
            "SELECT at_ns,cell,cid,body FROM audit WHERE kind='settled' AND at_ns>=? AND at_ns<? AND segment<=? ORDER BY at_ns,seq",
            (FIRST, END, seal)):
        assert (cell, cid) not in seen
        seen.add((cell, cid))
        body = json.loads(raw)
        pnl = Decimal(body['known_pnl'])
        day = 1 if ns < START else 2
        totals = daily[day, cell]
        totals['pnl'] += pnl
        if pnl > 0:
            totals['wins'] += 1
            totals['profit'] += pnl
        elif pnl < 0:
            losses[cell].append((day, cid, str(pnl)))
            totals['losses'] += 1
            totals['loss'] += pnl
for cell in sorted(CELLS):
    capital, price, _ = cell.split('|')
    benchmark = targets[capital, price]
    one = daily[1, cell]['pnl']
    two = daily[2, cell]
    assert one == Decimal(first['cells'][cell]['settled_net_usd'])
    flows = second['cells'][cell]
    assert two['pnl'] == sum(Decimal(flows[group].get('realized_known_pnl_usd',0)) for group in ('carried','new'))
    print(cell, 'T2 daily', benchmark, 'day1', one, 'day2', two['pnl'], 'wins', two['wins'], 'gross gains', two['profit'],
          'losses', two['losses'], 'gross losses', two['loss'], '48h', one + two['pnl'], 'T2 48h', 2 * benchmark)
    for row in losses[cell]:
        print('losing settlement', *row)
PY
```

Повторный запуск из этого файла дал SHA-256 вывода `b3a4343acf53aca5812230cc927ed0b9b9ed139cba42677d0959ac01d6b39118`.

</details>
