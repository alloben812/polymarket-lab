# Первые сделки, сохранённые по прежней корзине C13, 2 декабря

Первой стала публичная продажа **20,61 доли NO по $0,999** в 19:38:37 UTC на рынке «Ровно 11 °C в Париже 2 декабря». В 19:45 сохранены ещё пять сделок по позиции другого бумажного счёта. В обоих случаях общий счётчик рынка совпал с числом подробных записей. Ни одна из шести сделок не привела к исполнению бумажной заявки.

| Минута UTC | Источники токенов для этой минуты | Что увидела публичная лента | Последствие для бумажного счёта |
|---|---|---|---|
| 19:38 | Оба списка наград прочитаны. Общий сбор дал маршруты для 18 124 токенов. Парижской пары среди них не было. Были известны токены ещё пяти рынков. | Одна продажа NO по $0,999, 20,61 доли. | В обеих моделях А сохранилась позиция **20 NO**, известная себестоимость **$15,20**. На этом рынке в текущей корзине заявок не было. |
| 19:45 | Ответ на запрос списка `current` пришёл после срока. Общий снимок насчитал 9 000 подходящих рынков, но не закрыл ни один список и не получил ни одной пары книг. Из прежних решений и позиций подтверждались токены 46 рынков. | На рынке «Следующее правительство Израиля будет сформировано до 30 июня 2027» купили пять раз **NO по $0,135**, всего **81,5 доли**. В 19:45:10 купили 25, в 19:45:16 — 10,5, 25 и 10,5, в 19:45:22 — 10,5. | На обеих моделях В ещё до этих сделок объём старого исполнения был неизвестен. Подтверждённых долей было 0, состояние неопределённости сохранилось. |

Дополнительные пары известны из решений, сохранённых до минуты. Оба рынка находились вне текущих выбранных корзин. А и В получили все относящиеся к их позиции подробности, в учёте не возникло новых разрывов по этим рынкам. Свободные деньги в этих минутах сохранились на уровне $6,20/$0 у А и $6,09/$15,29 у В (консервативная/оптимистичная модель). Публичная продажа NO в Париже не подтверждает расчёт официального исхода.

### Воспроизведение

Команда проверяет 29 последовательных запечатанных минут с 19:17 по 19:45, отдельные стороны и объёмы всех шести сделок, обе записи реестра до и после, а также отсутствие бумажных проводок. Времена сделок в выводе приведены в секундах Unix. Два запуска дали SHA-256 `d0c1b28eda649bf1c694a0bcbbff26203eb4c644128c3d4ef89872a3ad45b0a7`.

```sh
set -o pipefail
latency/.venv/bin/python - <<'PY' | shasum -a 256
from contextlib import closing
from hashlib import sha256
import json
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME, account_home, unpack
from latency.rewards.quoter_variants import verify_decision
from latency.rewards.trades import market_tokens, slot_path

root = HOME.parent
first = 29937317
targets = [(29937338, 'A', 29935199), (29937345, 'V', 29935611)]
previous = print_receipt(root, first-1)
assert previous['complete'] and 'paper_pair_prints' not in previous
for t in range(first, targets[-1][0]+1):
    q = print_receipt(root, t)
    assert q['complete'] and q['bracket_older_s'] < t*60 < (t+1)*60 <= q['bracket_latest_s']
    assert not q['unavailable_paper_accounts']
    assert q['paper_pair_prints'] == {29937338: 1, 29937345: 5}.get(t, 0)
print('first consecutive prospective receipts', first, t, t-first+1)
for t, owner, identified in targets:
    q = print_receipt(root, t)
    listed = market_tokens(root, t)
    extra = [p for p in q['rewarded_prints'] if p[2] not in listed]
    assert len(extra) == q['paper_pair_prints']
    cid, = {p[1] for p in extra}
    assert q['counts'][cid] == len(extra)
    slot = json.loads((root / 'slots' / f'{t}.json').read_bytes())
    print('source minute, hash, routes from listing, supplementary markets',
          t, sha256(slot_path(root, t).read_bytes()).hexdigest(), len(listed), q['paper_pair_markets'])
    print('listing', {k:slot[k] for k in ('eligible','universe_closed','multi_closed','both_books','errors')})
    for name in 'ABV':
        with closing(read_only(account_home(HOME,name)/'paper.sqlite')) as db:
            db.execute('BEGIN')
            if name == owner:
                p, ts, why = db.execute('SELECT payload,observed_ms,reason FROM decisions WHERE minute=?',(identified,)).fetchone()
                assert identified < t and why == 'sealed'
                identity, = [r for r in verify_decision(db,identified,p,ts,why,name)['rows'] if r['cid']==cid]
                assert all(p[2] == identity['tokens'][1] for p in extra)
                print('verified market and NO', identity['slug'], sorted((p[0],p[3],p[4],p[5]) for p in extra))
            p, a, logs = db.execute('SELECT payload,audit,records FROM decisions JOIN accounted USING(minute) WHERE minute=?',(t,)).fetchone()
            proof = unpack(a)
            inputs = [e for e in proof['inputs'] if e['kind']=='trade' and e['cid']==cid]
            assert cid not in unpack(p)['roster'] and cid not in proof['unmatched_markets']
            assert proof['public_prints_available'] and not unpack(logs)
            if name != owner:
                assert not inputs
                continue
            assert sorted((e['ts_ms']//1000,e['side'],e['price'],e['size']) for e in inputs) == sorted((p[0],p[3],p[4],p[5]) for p in extra)
            assert all(e['outcome']==1 for e in inputs)
            prior = unpack(db.execute('SELECT audit FROM accounted WHERE minute=?',(t-1,)).fetchone()[0])['summary']
            for model, after in sorted(proof['summary'].items()):
                def position(state):
                    pos, = [i for i in state['open_inventory'] if i['cid']==cid]
                    return [pos[k] for k in ('yes_shares','no_shares','cost_usd','uncertain')]
                assert position(prior[model]) == position(after)
                assert prior[model]['free_usd'] == after['free_usd']
                print(name,model,position(after),round(after['free_usd'],2))
PY
```
