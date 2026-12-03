# 3 сентября. Восемь часов подряд с котировками и сделками в архиве

В контрольном часу с 12:00 до 12:59 UTC котировки и сообщения о сделках присутствуют во всех 60 минутах. Все эти минуты покрываются уже 17 категориями, общими с 26 и 31 августа. Последняя из 18 опубликованных категорий сентября, `world`, была обработана на Mac 3 декабря в 00:41:41 UTC. Вместе с прошлой проверкой подтверждены **480 последовательных минут с обоими видами сообщений, с 05:00 до 12:59 UTC**. Речь о времени получения сообщений архивом. [Предшествующие семь часов](sep03_control_1100.md)

| Категории за 12:00–12:59 | Строк архива | Минут с котировками / сделками | Разных рынков с котировками / сделками |
|---|---:|---:|---:|
| 17 общих с обеими августовскими датами | 49 457 962 | 60 / 60 | 159 811 / 3 738 |
| Все 18 из сентябрьского манифеста | 49 462 262 | 60 / 60 | 159 831 / 3 739 |

В каждой из 18 категорий котировки встречались каждую минуту, а сделки — хотя бы раз за час. Сделки в каждой минуте встречались в восьми категориях — криптовалюты, выборы, киберспорт, финансы, геополитика, поп-культура, спорт и погода. Дополнительная категория `unknown` дала 4 300 строк, 20 рынков с котировками и один рынок с сообщением о сделке в одной минуте. В таблице рынки дедуплицированы по идентификатору между категориями.

<details>
<summary>Воспроизведение по запечатанным минутным маскам и манифесту</summary>

SHA-256 комплекта входов по общим 17 категориям — `b92974020df7839d6349a9ab0c459463897b6d875a74a6053708b4d8d1c53728`, по полным 18 — `ee0f50ed44eeb256eaf9a8c1f54906197244a33353226bf6ac00b660814ba9dc`.

SHA-256 вывода — `f4a6012923b612e2aa3c7472693f62559e93af1cf1036374b53a1bfd9ef65344`. Из корня рабочего клона:

```sh
latency/.venv/bin/python - <<'PY'
from functools import reduce
from hashlib import sha256
from operator import or_
import json
from latency.archive_compare.aug31_trade_gap import read_sources
from latency.archive_compare.stale_scan import OUT
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA

hour='2026-09-03T12'
def names(h):
    m=json.loads((OUT/'manifests'/(h+'.json')).read_bytes())
    categories=[f['category'] for f in m['files']]
    assert len(set(categories))==len(categories)
    return set(categories)
def bits(v,i):return reduce(or_,(row[i] for row in v.values()),0)
def fingerprint(entries):return sha256(json.dumps(entries,sort_keys=True,separators=(',',':')).encode()).hexdigest()
with transfer_lock(DATA):
    common=names('2026-08-26T12'); allcats=names(hour)
    assert common==names('2026-08-31T12') and allcats-common=={'unknown'} and common<=allcats and len(common)==17
    refs={};cats={};qu=set();tr=set();qbits=0;tbits=0;nrows=0
    for cat in sorted(common)+['unknown']:
        _,summary,mask,refs[cat]=read_sources(hour,cat)
        rows=mask['markets'];n=summary['rows']
        assert sum(r[0] for r in rows.values())==n and len(rows)==summary['markets']
        q,t=bits(rows,2),bits(rows,3)
        cq={cid for cid,r in rows.items() if r[2]};ct={cid for cid,r in rows.items() if r[3]}
        cats[cat]=(n,q.bit_count(),t.bit_count(),len(cq),len(ct))
        qu.update(cq);tr.update(ct);qbits|=q;tbits|=t;nrows+=n
        if len(refs) in (17,18):
            print(len(refs),'rows',nrows,'quote/trade CIDs',len(qu),len(tr),'quote/trade minutes',qbits.bit_count(),tbits.bit_count(),'range',min(i for i in range(60) if tbits>>i&1),max(i for i in range(60) if tbits>>i&1),'inputs',fingerprint(refs))
    print('full quote categories',sum(v[1]==60 for v in cats.values()),'any trade categories',sum(v[2]>0 for v in cats.values()))
    print('60 trade minutes',', '.join(c for c,v in cats.items() if v[2]==60))
    print('unknown rows, quote/trade minutes, quote/trade CIDs',cats['unknown'])
PY
```

</details>
