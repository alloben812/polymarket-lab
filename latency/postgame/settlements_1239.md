# Победа Валльберг закрыла последнюю заявку группы 10:19 у малого банка при 0,995

2 декабря в 12:33:02.010669 UTC движок рассчитал победу Нелли Тараба Валльберг. Для банка $1 000 при лимите 0,995 это был последний неизвестный исход из группы разрыва 10:19. В обеих моделях очереди нижняя граница бумажного результата всей группы выросла с −$49,62980 до **+$0,36895**. Верхняя сохранилась на уровне +$4,02000. Подтверждённая прибыль получена на Сафта и Нугрохо. По самой Валльберг у каждой модели было ноль подтверждённых долей и $0 подтверждённой прибыли. [Границы на 12:24](gap_1019_bounds_at_1224.md) · [Расчёты Сафта и Нугрохо](settlements_1224.md)

Mac получил исход Валльберг по WebSocket в 12:27:13.637086 UTC, затем подтвердил его по Gamma. Все восемь заявок были на выигравшей стороне. Каждая вернула $50 резерва. Число долей, которые могли дополнительно исполниться в пропущенной ленте, остаётся в пределах 0–50,50 по лимиту 0,990 и 0–50,25 по 0,995. Поэтому исход устранил потенциальный убыток по этой заявке до $49,99500 или $49,99875 соответственно, сохранив возможную прибыль верхней границы.

| Банк, $ | Лимит | Очередь | Открыто заявок группы | Нижняя граница группы, $ | Верхняя граница группы, $ |
|---:|---:|---|---:|---:|---:|
| 1 000 | 0,990 | Консервативная | 1 | −49,39850 | +8,08000 |
| 1 000 | 0,990 | С учётом отмен | 1 | −49,25710 | +8,08000 |
| 1 000 | 0,995 | Обе, по отдельности | 0 | +0,36895 | +4,02000 |
| 5 000 | 0,990 | Консервативная | 5 | −199,38350 | +16,16000 |
| 5 000 | 0,990 | С учётом отмен | 5 | −199,24210 | +16,16000 |
| 5 000 | 0,995 | Обе, по отдельности | 3 | −149,62730 | +7,53750 |

За окно **[12:24, 12:39) UTC** это единственный официальный расчёт в группе. К отсечке известен исход 27 из 32 рынков, рассчитаны 170 из 188 заявок. Ранее опубликованные границы для связанных рынков одного футбольного матча сохранены. Таблица относится к группе бумажных заявок при обычном бинарном расчёте и полученных к отсечке исходах.

Команда сверяет снимок на 12:24, запечатанные строки WebSocket и Gamma, полный список новых расчётов в группе и размеры заявок. Затем она прибавляет к прежней нижней границе максимальную стоимость заявки на Валльберг, которую после её победы невозможно проиграть. [Проверка первичных данных](settlements_1036.py)

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3
from latency.postgame.gap_1019_bounds_at_1224 import FOOTBALL, MARKET_ROWS, ROOT, report
from latency.postgame.first_fill import read_evidence
from latency.postgame.settlements_1036 import receipt

prior = report()
start, stop = prior['cutoff_exclusive_ns'], 1796215140000000000
ws = '01796214420030788000.jsonl.zst'
catalog = '01796214780013958000.jsonl.zst'
r = receipt(start=start, stop=stop, sources=[((ws,21679),(catalog,2308),(catalog,2309))])
((slug, market),) = r['markets'].items()
assert market['winner'] == prior['open_sides'][slug] == 'Nellie Taraba Wallberg'
assert set(market['accounts']) == set(prior['cells'])
raw, _ = read_evidence(ROOT, [(seg,i) for seg,rows in MARKET_ROWS.items() for i in rows])
football = tuple(m['condition_id'] for m in raw.values() if m['event_id'] == FOOTBALL)
assert len(set(football)) == 3
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    new_outcomes = set(db.execute("""
        SELECT DISTINCT a.cid FROM audit a
        JOIN audit g ON g.cid=a.cid AND g.kind='censored' AND g.at_ns=?
        WHERE a.at_ns>=? AND a.at_ns<? AND a.kind IN ('market_closed','settled')
    """, (prior['gap_ns'], start, stop)))
    assert len(new_outcomes) == 1
    ((cid,),) = new_outcomes
    assert db.execute("SELECT count(*) FROM audit WHERE cid=? AND kind='settled' AND at_ns>=? AND at_ns<?",
                      (cid,start,stop)).fetchone()[0] == 8
    assert not db.execute("""
        SELECT 1 FROM audit WHERE kind IN ('outcome_conflict','payout_revoked')
          AND at_ns>=? AND at_ns<? AND cid IN
          (SELECT cid FROM audit WHERE kind='censored' AND at_ns=?) LIMIT 1
    """, (start, stop, prior['gap_ns'])).fetchone()
    assert not db.execute("""
        SELECT 1 FROM audit WHERE kind='market_closed' AND at_ns>=? AND at_ns<?
          AND cid IN (?,?,?) LIMIT 1
    """, (start, stop, *football)).fetchone()
r['bounds_usd'] = {}
for cell, prev in sorted(prior['cells'].items()):
    order = market['accounts'][cell]
    assert order['known_shares'] == order['known_pnl_usd'] == '0'
    limit = Decimal(cell.split('|')[1])
    low = prev['total_pnl_low'] + limit * Decimal(order['upper_shares'])
    r['bounds_usd'][cell] = [prev['open']-1, str(low), str(prev['total_pnl_high'])]
print(r['bounds_usd'])
print(sha256((json.dumps(r, sort_keys=True, indent=2) + '\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `a7d0cd7c0b3a3233c525f889434fdd2111c8c6ad2b105f07086a4b3e412721a9`.
