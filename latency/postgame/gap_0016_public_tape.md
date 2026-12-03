# Независимая публичная лента во время спортивного разрыва 3 декабря

Спортивный Mac потерял очередь по 202 бумажным заявкам на 31 рынке с 00:16:46.085465 до 00:18:35.860818 UTC. Публичная лента C-13 полностью прошла три минутных окна по времени API. На **29 рынках** с 186 вариантами заявок за три минуты не нашлось ни одной строки с установленным идентификатором этого рынка. Остальные два рынка имели по одной такой строке в 00:16. [Спортивный разрыв и подтверждённые до него доли](gap_20261203_0016.md)

| Минута UTC | Строки с установленным рынком на всей площадке | Из них на 31 рынке | Строки без установленного рынка | Минимум рынков из 31 без публичной строки в этой минуте¹ |
|---|---:|---:|---:|---:|
| 00:16 | 598 | 2 | 16 | 13 |
| 00:17 | 692 | 0 | 11 | 20 |
| 00:18 | 871 | 0 | 10 | 21 |

¹ Одна строка публичной ленты относится к одному рынку. Даже если каждая неопознанная строка 00:17 относится к отдельному рынку группы, она затронет не более 11 рынков. Эта минута целиком попала в паузу. В крайних минутах наблюдаемая пауза занимает лишь часть минуты. За три минуты вместе 37 неопознанных строк, и состав рынков без строк мог меняться. Определить рынок с гарантированным нулём дополнительных покупок на протяжении **всего** перерыва по этим квитанциям нельзя.

**Две сделки до перерыва.** Спортивная лента отдельно сохранила две транзакции с различными хешами. Обе — продажи выбранного для бумажной покупки токена по $0,999, выше обоих лимитов $0,990 и $0,995.

| Выбранная сторона | Объём, доли | Время площадки UTC | Приём Mac UTC | Строка спортивной ленты |
|---|---:|---|---|---:|
| Joaquin Sabina | 46,99 | 00:16:35.300 | 00:16:37.943463 | 3300 |
| Adam Lynch | 149,94 | 00:16:44.664 | 00:16:44.631269 | 7334 |

Именно эти два рынка встречаются в счётчиках C-13, у каждого по восемь модельных заявок. Для них C-13 сохранила только минутное число. По всем 31 рынкам в `rewarded_prints` нет детальных строк, а ни один из 62 токенов не входил в поминутный справочник для восстановления отсутствующего идентификатора или в дополнительные пары бумажных счетов C-13. Минутная запись и спортивная транзакция могут описывать одну сделку. Общий хеш, точная секунда и объём для их сопоставления в C-13 отсутствуют. Дополнительный доказанный объём исполнения по этой проверке равен нулю. Остаток заявок сохраняет неопределённость.

### Воспроизведение

Из корня рабочего клона. Проверяются состав группы, свидетели с обеих сторон каждой UTC-минуты, сохранённые счётчики, справочник токенов, хеши минутных квитанций и исходные спортивные строки.

```sh
latency/.venv/bin/python - <<'PY'
import json
import sqlite3
from collections import Counter
from hashlib import sha256
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.capture import read_segment
from latency.postgame.first_fill import ROOT, utc
from latency.rewards.quoter_account import print_receipt
from latency.rewards.trades import market_tokens, slot_path
from latency.rewards.quoter_trade_tokens import paper_tokens
from latency.run import DATA

db = sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)
rows = Counter(dict(db.execute("SELECT cid,count(*) FROM audit WHERE kind='censored' AND at_ns=1796257006085465000 GROUP BY cid")))
assert len(rows) == 31 and sum(rows.values()) == 202
tokens = {t for cid in rows for t in json.loads(db.execute(
    "SELECT body->'$.tokens' FROM markets WHERE cid=?", (cid,)).fetchone()[0])}
assert len(tokens) == 62
root = ROOT.parent/'rewards'
seen = set()
for tick in range(29937616, 29937619):
    tape = print_receipt(root, tick)
    assert tape['bracket_older_s'] < tick*60 < (tick+1)*60 <= tape['bracket_latest_s']
    matches = {cid:n for cid,n in tape['counts'].items() if cid in rows}
    seen.update(matches)
    assert not any(p[1] in rows for p in tape['rewarded_prints'])
    listed = market_tokens(root,tick)
    extra, unavailable = paper_tokens(root,tick,listed)
    assert not unavailable and tokens.isdisjoint(listed) and tokens.isdisjoint(extra)
    print(tick, sum(tape['counts'].values()), matches, tape['unresolved_other_rows'],
          sha256(slot_path(root,tick).read_bytes()).hexdigest())
print('zero',len(rows.keys()-seen),sum(rows[cid] for cid in rows.keys()-seen))
files = ['01796256960052002000','01796256990011090000','01796257115658621000']
with transfer_lock(DATA):
    for name in files:
        for i, p in enumerate(read_segment(ROOT/'segments'/(name+'.jsonl.zst'))):
            if p['kind']=='last_trade_price' and p['condition_id'] in rows:
                print(name, i, p['condition_id'], p['transaction_hash'], p['venue_ms'],
                      utc(p['recv_ns']), p['side'], p['price'], p['size'])
PY
```
