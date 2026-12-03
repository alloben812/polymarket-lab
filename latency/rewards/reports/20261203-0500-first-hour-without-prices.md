# Первый полный час без стаканов по 855 рынкам

3 декабря с 04:00 до 05:00 UTC дисковая защита остановила все 60 минутных обходов. Это первый из 56 полных часов серии, за который Mac не получил ни одного снимка. В выборке из 855 рынков отсутствуют все 51 300 возможных наблюдений. Для обоих способов измерения конкуренции знаменатель равен нулю. Доля рынков без конкурентов, доля возможной награды и её взвешенная оценка за этот час неизвестны. В 05:00:55 UTC панель опубликовала 96 строк до 05:00. С локальным CSV совпали все 1 440 полей. [Зафиксированная версия панели](https://github.com/alloben812/polymarket-lab/blob/96d0d1623a84f60fe20599b5beb0ee6a44e1731e/latency/codex-status.json).

Каждая из трёх бумажных стратегий записала 60 решений. Свежих книг и выбранных рынков было по ноль во всех этих решениях. На границе 05:00 все три отбора снова дали пустые корзины. Из 54 часовых отборов, в которых участвовали все три стратегии, пять закончились пустыми корзинами у всех. В 04:00 и 05:00 это впервые произошло два часа подряд. Последний доступный снимок перед разрывом получен в 03:27:59.466 UTC. [Предыдущий час с частичной записью](20261203-0400-rosters.md).

К 05:20 UTC все шесть бумажных счетов завершили учёт за 04:00–04:59. В [предварительном срезе в 05:00](https://github.com/alloben812/polymarket-lab/blob/6b3d7f1df4b5dd64b0f3a23379f9f73aecd8372e/latency/rewards/reports/20261203-0500-first-hour-without-prices.md) были доступны первые 40 минут. За весь час новых постановок, покупок, расчётов или начислений по счетам не было. На 32 отслеживаемых рынках за 60 минут остались неизвестными все 1 920 рынко-минут торговой активности.

К концу часа модели учитывали подтверждённые доли на 26 разных рынках. На 10 рынках оставалось неизвестным исполнение прежних заявок, четыре рынка входят в обе группы. Во всех шести моделях число позиций с полностью измеренной ценой выхода равно нулю. Выручка от продажи после комиссии неизвестна.

| Бумажный счёт | Рынки с подтверждёнными долями | Рынки с неизвестным исполнением | Себестоимость подтверждённых долей | Свободно | В резерве |
|---|---:|---:|---:|---:|---:|
| А/P | 13 | 1 | $169,20 | $10,80 | $189,20 |
| А/O | 14 | 2 | $160,60 | $7,00 | $193,00 |
| Б/P | 14 | 2 | $146,14 | $13,46 | $186,54 |
| Б/O | 16 | 2 | $160,54 | $14,06 | $185,94 |
| В/P | 3 | 5 | $7,51 | $6,09 | $193,91 |
| В/O | 4 | 3 | $68,31 | $15,29 | $184,71 |

У каждой строки свой стартовый бюджет $200. Таблица сохраняет учтённые суммы предыдущего часа. Даже при известной себестоимости итог продажи в этом окне остаётся неизвестным.

<details>
<summary>Как повторить проверку</summary>

Проверка охватывает все 60 минут решений и финансового учёта. Конечные суммы сравниваются с остатками на 03:59, а оценка выхода взята из почасового отчёта для каждой модели. Подготовка спредов за фиксированный интервал командой `latency/.venv/bin/python -m latency.rewards.age_spread prepare --start 29937840 --end 29937900` вернула `source_minutes=0, added_market_snapshots=0, missing_files=0`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
import csv, json, subprocess
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt, report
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
holdings, unknown_fills = set(), set()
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
        accounted = db.execute(
            'SELECT minute,audit,records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute',
            (start, stop)).fetchall()
        assert [m for m,_,_ in accounted] == list(range(start, stop))
        for minute, audit, _ in accounted:
            unmatched.update((minute, cid) for cid in unpack(audit)['unmatched_markets'])
        print(name, 'decisions', len(rows)-1, 'ranking', rows[-1][3], 'accounted', len(accounted),
              'with tape', sum(unpack(a)['public_prints_available'] for _,a,_ in accounted),
              'entries', dict(Counter(r['kind'] for _,_,rec in accounted for r in unpack(rec))))
        baseline = unpack(db.execute('SELECT audit FROM accounted WHERE minute=?', (start-1,)).fetchone()[0])['summary']
        cfg = json.loads((account_home(HOME,name) / 'campaign.json').read_text())
        with closing(read_only(HOME/'paper.sqlite')) as base:
            base.execute('BEGIN')
            doc = report(db, start, stop, campaign_start=cfg['start_minute'], variant=name,
                         universe_db=base, rewards_root=HOME.parent)
        assert doc['coverage']['accounted_minutes'] == 60 and not doc['selected_markets_in_period']
        for queue, state in doc['account_at_end'].items():
            owned = {p['cid'] for p in state['open_inventory'] if p['yes_shares']+p['no_shares'] > 0}
            uncertain = set(state['uncertain_markets'])
            holdings.update(owned)
            unknown_fills.update(uncertain)
            exit_quote = doc['period_detail']['exit_depth'][queue]
            assert exit_quote['fully_priced_positions'] == 0 and exit_quote['net_pnl_usd'] is None
            assert all(state[k] == baseline[queue][k] for k in (
                'free_usd', 'locked_usd', 'inventory_cost_usd', 'settlement_pnl_usd',
                'fills', 'reward_raw_usd', 'reward_credited_lower_bound_usd', 'reward_final_usd'))
            print(name+queue, 'confirmed markets', len(owned), 'uncertain', len(uncertain),
                  'cost/free/reserved', *(round(state[k],2) for k in ('inventory_cost_usd','free_usd','locked_usd')))

print('distinct confirmed/uncertain/overlap', len(holdings), len(unknown_fills), len(holdings & unknown_fills))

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
A decisions 60 ranking missing_recent_book accounted 60 with tape 0 entries {}
AP confirmed markets 13 uncertain 1 cost/free/reserved 169.2 10.8 189.2
AO confirmed markets 14 uncertain 2 cost/free/reserved 160.6 7.0 193.0
B decisions 60 ranking missing_recent_book accounted 60 with tape 0 entries {}
BP confirmed markets 14 uncertain 2 cost/free/reserved 146.14 13.46 186.54
BO confirmed markets 16 uncertain 2 cost/free/reserved 160.54 14.06 185.94
V decisions 60 ranking missing_recent_book accounted 60 with tape 0 entries {}
VP confirmed markets 3 uncertain 5 cost/free/reserved 7.51 6.09 193.91
VO confirmed markets 4 uncertain 3 cost/free/reserved 68.31 15.29 184.71
distinct confirmed/uncertain/overlap 26 10 4
shared rankings, empty, consecutive pairs 54 5 [(29937840, 29937900)]
markets without tape 32 market-minutes 1920
cohort 855 as of 2026-12-03T05:00Z public rows 96
by_30s 60 0 51300
observed 60 0 51300
```

</details>
