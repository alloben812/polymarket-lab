# Какие рынки попали в третий день отбора А

С 2 декабря 22:11 до 3 декабря 22:11 UTC в корзине А побывали 27 разных рынков. Первые 49 минут действовал отбор предыдущего часа. Из 24 новых почасовых отборов пять выбрали по десять рынков, всего 24 разных контракта. С 04:00 UTC все 19 следующих корзин были пусты. Свежих книг для отбора не было.

Из 50 включений в новые корзины **15 приходились на рынки младше 6 часов, 28 — от 6 до 24 часов, 6 — от 1 до 3 суток, одно — от 3 суток**. Возраст отсчитан от `Gamma market.createdAt` до часовой границы. У 40 из 50 включений локальная квитанция даты создания уже существовала к отбору. Для остальных 10 возраст определён по квитанции, полученной позже. Все 27 идентификаторов и обе стороны каждого контракта совпали с решениями А.

Четыре выбранных контракта были созданы уже внутри этих суток. Это Гади Айзенкот как человек года TIME, показания Говарда Латника перед Конгрессом и два вопроса о том, скажет ли Дженсен Хуанг «Fifth» и «Howard» или «Lutnick». Для контракта Гади Gamma отдельно указывает начало приёма заявок 2 декабря в 22:50:36 UTC. Запись рынка создана в 22:50:27.433, первая вошедшая в решение А книга получена в 22:58:21.503, рынок выбран в 23:00. [Квитанция Gamma по Гади](../../dated_records/time_gadi_dec02.md)

| Модель и рынок | Возраст при постановке | Постановки | Пробы с известной суммой / без оценки | Известная модельная награда до порога, $ |
|---|---|---:|---:|---:|
| P · Буэнос-Айрес, ровно 30 °C 4 декабря | 6–24 ч | 81 | 72 / 9 | 0,257114 |
| P · Гади Айзенкот | До 6 ч | 1 | 1 / 0 | 0 |
| O · Говард Латник | До 6 ч | 20 | 19 / 1 | 1,713545 |

Обе модели получали одни и те же решения. Среди 3 490 выбранных пар «рынок и минута» согласованная средняя цена имелась у 3 037. Правила допустили 2 896 из них, а целевая проверка к 30-й секунде подтвердила пару книг у 2 441 из допущенных. Награда рассчитана только для выставленной модельной заявки по доле пула в пробе на 30-й секунде. У P восемь пропущенных проб опирались на книгу, полученную ещё до постановки, а для одной подходящей книги не сохранилось. У O единственной пропущенной пробе предшествовал разрыв ленты по этому же рынку. Денежная выплата по этим наблюдениям неизвестна. [Правила и ограничения модели](../paper.md)

## Воспроизведение

Команда для рабочего клона Mac сверяет все 1 440 минутных решений и строк учёта третьих суток. Суммы печатаются отдельно для P и O. SHA-256 27 использованных квитанций дат создания — `f0fd049c3e307f5afeff05a7a4294b7477681c855a7660b818b45b8b0e07d648`. SHA-256 полного вывода — `1ff2b50a3049c514c862ebb25c8e8adbe7015476b631ba7e5a791ea34e163ef8`.

```sh
PYTHONDONTWRITEBYTECODE=1 nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import age_bucket, read_only
from latency.rewards.quoter import HOME
from latency.rewards.quoter_store import unpack

start, end = 29937491, 29938931
ages, receipts, quotes = Counter(), Counter(), defaultdict(Counter)
selected, verified = set(), set()
query = ('SELECT d.minute,d.payload,a.records FROM decisions d JOIN accounted a USING(minute) '
         'WHERE d.minute>=? AND d.minute<? ORDER BY d.minute')
with transfer_lock(DATA), closing(read_only(HOME/'paper.sqlite')) as db:
    db.execute('BEGIN')
    meta = json.loads((HOME.parent/'creation/markets.json').read_bytes())['markets']
    for i,(t,decision,records) in enumerate(db.execute(query,(start,end)),1):
        assert t == start+i-1
        d = unpack(decision)
        selected.update(d['roster'])
        for row in d['rows']:
            cid = row['cid']
            assert meta[cid]['tokens'] == row['tokens']
            verified.add(cid)
        if t%60 == 0:
            for cid in d['roster']:
                ages[age_bucket(t*60000,meta[cid]['created_ms'])] += 1
                receipts['prior' if meta[cid]['retrieved_ms']<t*60000 else 'later'] += 1
        for r in unpack(records):
            if r['kind'] not in ('quote','sample'):
                continue
            m = meta[r['cid']]
            by_market = quotes[r['model'],m['slug'],age_bucket(t*60000,m['created_ms'])]
            if r['kind']=='quote':
                by_market['placed'] += 1
            else:
                by_market[r['status']] += 1
                if r['reward_usd'] is not None:
                    by_market['known_usd'] += r['reward_usd']
    assert i == 1440 and selected == verified
    digest = sha256()
    for cid in sorted(selected):
        digest.update(json.dumps([cid,meta[cid]],sort_keys=True,separators=(',',':')).encode()+b'\n')
    print(len(selected),digest.hexdigest(),dict(ages),dict(receipts))
    for key in sorted(quotes):
        print(key,dict(quotes[key]))
PY
```
