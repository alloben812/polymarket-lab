# Anubis в корзине В, 2 декабря, срез на 17:54 UTC

В 17:33 UTC из обоих публичных списков наград исчез рынок на то, станет ли Anubis самой часто запрещаемой картой турнира PGL Major Singapore. С 17:00 до 17:54 регистратор полностью прочитал оба списка 54 раза. В первых 33 обходах ставка составляла $70 в сутки на рынок и имелись обе книги. В следующих 21 обходе рынок отсутствовал.

| Время UTC | Наблюдение |
|---|---|
| 17:32:08.571 | Последние книги общего скана. Покупка/продажа YES 0,943/0,981, NO 0,019/0,057. |
| 17:33:00 | Последнее решение В с ценой. Данные получены в 17:32, середина YES 0,962, требуемый залог пары $19,10. |
| 17:33:29.216 | Отдельный адресный запрос ещё получил YES 0,944/0,979 и NO 0,021/0,056. |
| 17:34–17:53 | Anubis оставался в часовом составе В, но во всех 20 решениях строка оценки отсутствовала. Последующие цены и ставка неизвестны. |

В 34 решениях с пригодной ценой для пары требовалось **$18,80–19,10**. Свободны были **$6,09 и $15,29** у консервативной и оптимистичной моделей В соответственно. По Anubis открытой позиции не было. За проверенный интервал модели В не разместили и не исполнили заявок. Полная публичная лента за 54 минуты содержит шесть сделок на рынке Anubis, все в 17:25, у всех сохранились подробные записи.

### Проверка на Mac

Команда из корня проекта сверяет минутные списки и книги, адресную пробу, предварительно сохранённые решения В и закрытый учёт обеих моделей. Два запуска дали SHA-256 `f418fb779104350a2da322b32361c5e6a7cc1d4fad0d090ef3edb674c95b1f8c`. [Чтение запечатанных списков и книг](brenda_1600.py)

```sh
set -o pipefail
latency/.venv/bin/python - <<'PY' | shasum -a 256
from contextlib import closing
from latency.rewards.reports.brenda_1600 import HOME, ROOT, listing, prices, utc
from latency.rewards.quoter_variants import account_home, verify_decision
from latency.rewards.quoter_probe import read_sample
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_store import unpack
from latency.rewards.age_spread import read_only

cid='0x5df9750dfe1b94afd8cb800dd4ff0f6537314cec38a55d432b652ed89b952966'
start,stop=29937180,29937234  # [17:00,17:54) UTC on December 2
listed, costs, probes, prints, cash = [], [], [], [], set()
with closing(read_only(account_home(HOME,'V')/'paper.sqlite')) as db:
    db.execute('BEGIN')
    for t in range(start,stop):
        m,_=listing(t,cid)
        if any(m.values()):
            listed.append(t)
            assert m['current_rates']==m['multi_rates']==[70] and set(m['books'])=={'Yes','No'}
        if t==start+32: print('last listed',utc(t*60000),m['books'])
        o=read_sample(HOME,t).get(cid)
        if o:
            probes.append((utc(o['book_ms']),prices(o['yes_book']),prices(o['no_book'])))
        tape=print_receipt(ROOT,t)
        assert tape and tape['bracket_older_s']<t*60<(t+1)*60<=tape['bracket_latest_s']
        detail=sum(p[1]==cid for p in tape['rewarded_prints'])
        count=tape['counts'].get(cid,0)
        if count or detail: prints.append((utc(t*60000),count,detail))
        raw,ts,reason,log,proof=db.execute("""SELECT payload,observed_ms,reason,records,audit
              FROM decisions JOIN accounted USING(minute) WHERE minute=?""",(t,)).fetchone()
        assert reason=='sealed'
        d=verify_decision(db,t,raw,ts,reason,'V')
        assert cid in d['roster']
        rows=[r for r in d['rows'] if r['cid']==cid]
        assert len(rows)==int(t<start+34)
        if rows:
            row,=rows
            assert row['eligible'] and row['mid'] is not None
            costs.append(row['collateral'])
        if t in (start+33,start+34):
            print('decision/source',utc(t*60000),utc(d['source_minute']*60000),
                  'mid',rows[0]['mid'] if rows else None,
                  'pair USD',rows[0]['collateral'] if rows else None)
        a=unpack(proof)
        assert a['public_prints_available'] and not unpack(log)
        for model,state in a['summary'].items():
            assert all(i['cid']!=cid for i in state['open_inventory'])
            cash.add((model,round(state['free_usd'],2)))
assert listed==list(range(start,start+33))
print('full scans, listed, absent',stop-start,len(listed),stop-start-len(listed))
print('last targeted YES and NO',probes[-1])
print('V: selected, priced, missing',stop-start,len(costs),stop-start-len(costs))
print('cost range, free',min(costs),max(costs),sorted(cash))
print('market trades: minute, count, detailed',prints)
PY
```
