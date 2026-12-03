# Первый полный час без стаканов по 855 рынкам

3 декабря с 04:00 до 05:00 UTC дисковая защита остановила все 60 минутных обходов. Это первый из 56 полных часов серии, за который Mac не получил ни одного снимка. В выборке из 855 рынков отсутствуют все 51 300 возможных наблюдений. Для обоих способов измерения конкуренции знаменатель равен нулю. Доля рынков без конкурентов, доля возможной награды и её взвешенная оценка за этот час неизвестны. В 05:00:55 UTC панель опубликовала 96 строк до 05:00. С локальным CSV совпали все 1 440 полей. [Зафиксированная версия панели](https://github.com/alloben812/polymarket-lab/blob/96d0d1623a84f60fe20599b5beb0ee6a44e1731e/latency/codex-status.json).

Каждая из трёх бумажных стратегий записала 60 решений. Свежих книг и выбранных рынков было по ноль во всех этих решениях. На границе 05:00 все три отбора снова дали пустые корзины. Из 54 часовых отборов, в которых участвовали все три стратегии, пять закончились пустыми корзинами у всех. В 04:00 и 05:00 это впервые произошло два часа подряд. Последний доступный снимок перед разрывом получен в 03:27:59.466 UTC. [Предыдущий час с частичной записью](20261203-0400-rosters.md).

На границе 05:00 учёт шести счетов дошёл до 04:39 включительно. За эти 40 минут новых проводок не было. На 32 рынках, за которыми продолжали следить счета, лента сделок отсутствовала все 40 минут. После исключения повторов это 1 280 рынко-минут с неизвестной торговой активностью. За последние 20 минут часа ещё шёл срок ожидания ленты. Новых запечатанных минут сделок за весь час — ноль. Для активных ранее позиций измерить цену выхода за этот период не удалось.

<details>
<summary>Как повторить проверку</summary>

Из корня проекта. Запрос к каждому реестру закрепляет финансовую границу на 04:39, поэтому результат воспроизводится после индексации остальных минут. Подготовка спредов за фиксированный интервал командой `latency/.venv/bin/python -m latency.rewards.age_spread prepare --start 29937840 --end 29937900` вернула `source_minutes=0, added_market_snapshots=0, missing_files=0`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
import csv, json, subprocess
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME, account_home, unpack
from latency.rewards.quoter_variants import verify_decision

REV = '96d0d1623a84f60fe20599b5beb0ee6a44e1731e'
start, stop = 29937840, 29937900  # 04:00–05:00 UTC
slots = [json.loads((HOME.parent / 'slots' / f'{tick}.json').read_bytes()) for tick in range(start, stop)]
assert all(slot['minute'] == tick and slot['reason'] == 'disk_guard' and not slot['complete']
           for tick, slot in zip(range(start, stop), slots))
print('blocked slots', len(slots), 'sealed trade minutes',
      sum(bool(print_receipt(HOME.parent, t)) for t in range(start, stop)))

unmatched = set()
rankings = []
for name in 'ABV':
    with closing(read_only(account_home(HOME, name) / 'paper.sqlite')) as db:
        db.execute('BEGIN')
        rows = db.execute('SELECT minute, payload, observed_ms, reason FROM decisions WHERE minute BETWEEN ? AND ? ORDER BY minute',
                          (start, stop)).fetchall()
        assert [r[0] for r in rows] == list(range(start, stop + 1))
        for tick, payload, observed, reason in rows:
            d = verify_decision(db, tick, payload, observed, reason, name)
            assert not d['roster'] and not d['rows'] and d['source_minute'] is None
            assert d['ranked_minute'] == tick - tick % 60 and not d['list_complete']
        rankings.append({m:bool(unpack(p)['roster']) for m,p in db.execute(
            'SELECT minute,payload FROM decisions WHERE minute % 60=0 AND minute<=?', (stop,))})
        prefix = db.execute('SELECT minute, audit, records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute',
                            (start, start + 40)).fetchall()
        assert [m for m,_,_ in prefix] == list(range(start, start+40))
        for m,a,_ in prefix:
            unmatched.update((m,cid) for cid in unpack(a)['unmatched_markets'])
        print(name, 'decisions', len(rows)-1, 'next ranking', rows[-1][3], 'accounted through 04:39', len(prefix),
              'with trade tape', sum(unpack(a)['public_prints_available'] for _,a,_ in prefix),
              'entries', dict(Counter(r['kind'] for _,_,b in prefix for r in unpack(b))))

shared = sorted(set.intersection(*(set(r) for r in rankings)))
empty = [m for m in shared if all(not r[m] for r in rankings)]
print('shared rankings, empty, consecutive pairs', len(shared), len(empty), [(m-60,m) for m in empty if m-60 in empty])
print('markets without tape', len({cid for _,cid in unmatched}), 'market-minutes', len(unmatched))
with (HOME.parent / 'hourly_pool_share/hourly.csv').open() as f:
    history = list(csv.DictReader(f))
asof = '2026-12-03T04:00Z'
first = next(row['hour_utc'] for row in history if row['window_state'] == 'full_hour' and int(row['recorded_minutes']) == 0)
assert first == asof
series = json.loads(subprocess.check_output(['git','show',REV + ':latency/codex-status.json']))['reward_pool_share_hourly']
print('cohort', series['cohort_count'], 'as of', series['as_of_utc'], 'public rows', len(series['rows']))
csv_rows = {(r['hour_utc'],r['mode']):r for r in history}
for published in series['rows']:
    source = csv_rows[published['hour_utc'],published['mode']]
    for key,value in published.items():
        assert (source[key] == '' if value is None else type(value)(source[key]) == value)
for row in (r for r in history if r['hour_utc'] == asof):
    event, = [r for r in series['rows'] if r['hour_utc'] == asof and r['mode'] == row['mode']]
    assert event['recorded_minutes'] == int(row['recorded_minutes']) == 0
    assert int(row['unrecorded_market_minutes']) == event['market_minutes'] == 51300
    for metric in ('empty', 'best', 'half'):
        assert int(row[metric + '_n']) == event[metric + '_n'] == 0
        for suffix in ('_share','_rate_weighted'):
            assert row[metric + suffix] == '' and event[metric + suffix] is None
    print(row['mode'], row['elapsed_minutes'], row['recorded_minutes'], row['unrecorded_market_minutes'])
PY
```

```text
blocked slots 60 sealed trade minutes 0
A decisions 60 next ranking missing_recent_book accounted through 04:39 40 with trade tape 0 entries {}
B decisions 60 next ranking missing_recent_book accounted through 04:39 40 with trade tape 0 entries {}
V decisions 60 next ranking missing_recent_book accounted through 04:39 40 with trade tape 0 entries {}
shared rankings, empty, consecutive pairs 54 5 [(29937840, 29937900)]
markets without tape 32 market-minutes 1280
cohort 855 as of 2026-12-03T05:00Z public rows 96
by_30s 60 0 51300
observed 60 0 51300
```

</details>
