# Две открытые теннисные позиции 2 декабря, срез на 16:24 UTC

На рынках Карлоса Марии Сарате и Далилы Спитери публичные сделки подтвердили новые покупки в бумажной модели с банком $5 000. При банке $1 000 денег на те же заявки не хватило. Оба матча оставались без официального исхода на отсечке. Каждая строка таблицы относится к одной модели очереди. Консервативная и учитывающая отмены модели дали одинаковые результаты.

| Рыночная сторона | Лимит | Куплено долей из заявки | Себестоимость по лимиту, $ | Результат по уже купленным долям при победе / поражении, $ |
|---|---:|---:|---:|---:|
| Carlos Maria Zarate | 0,990 | 33,72 из 50,50 | 33,38280 | +0,33720 / −33,38280 |
| Dalila Spiteri | 0,995 | 50,25 из 50,25 | 49,99875 | +0,25125 / −49,99875 |

При постановке каждой принятой заявки движок зарезервировал $50. К 16:24 UTC освобождения резерва и выплаты ещё не было. У Сарате при лимите 0,990 разница между резервом и себестоимостью купленной части составляла $16,61720. У Спитери после полной покупки при 0,995 оставалось $0,00125 округления. Её принятая заявка при 0,990 также удерживала $50 при нулевом исполнении. У моделей, пропустивших постановку, резерв по этой заявке равен нулю.

Сарате. В 16:12:00.085320 UTC на противоположной стороне куплены 178,17 доли по 0,010. Это соответствует 0,990 на стороне Сарате. В момент сделки впереди стояли 144,45 доли. Разница дала 33,72 купленной доли. На отсечке 16,78 доли оставались неисполненными. Лимит 0,995 на обоих банках пересекал лучшую цену продажи и был отклонён стратегией.

Спитери. Две публичные продажи по 0,991 пришли в 16:22:59.670962 и 16:23:03.032246 UTC. При нулевой очереди первая дала 28,16 доли. Из 36,32 доли второй сделки потребовались оставшиеся 22,09. На лимите 0,990 исполнений не было.

Код проверяет все восемь сценариев каждого рынка, направление и размер сделок в трёх запечатанных сегментах, очередь перед каждой сделкой, исходный резерв и отсутствие освобождения резерва до отсечки. Два запуска дали SHA-256 `335e946a9f47156c8ce468620f14853257b2c389d10c7740746fd82bdac1eca4`.

```sh
set -o pipefail
latency/.venv/bin/python - <<'PY' | shasum -a 256
from contextlib import closing
from decimal import Decimal as D
import json, sqlite3
from latency.postgame.engine import BUDGET
from latency.postgame.first_fill import ROOT, audit_rows, read_evidence, utc
from latency.postgame.settlements_1036 import confirmed_shares

start, stop = 1796227740000000000, 1796228640000000000  # [16:09, 16:24)
sql = """SELECT DISTINCT cid FROM audit WHERE kind='eligible_print' AND at_ns>=?
         AND at_ns<? AND CAST(body->>'$.fill' AS REAL)>0 ORDER BY cid"""
result = {}
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    db.execute('BEGIN')
    assert db.execute('SELECT max(through) FROM segments').fetchone()[0] >= stop
    for cid, in db.execute(sql, (start, stop)):
        rows = audit_rows(db, cid, stop)
        assert not any(r['kind'] in ('gap','censored','order_end','settled','market_closed') for r in rows)
        placements = [r for r in rows if r['kind']=='placed']
        refs = {(r['segment'],r['body']['row']) for r in rows if r['kind']=='eligible_print'}
        wire, hashes = read_evidence(ROOT, sorted(refs))
        tokens = json.loads(db.execute('SELECT body FROM markets WHERE cid=?',(cid,)).fetchone()[0])['tokens']
        market = dict(condition_id=cid, tokens=tokens)
        cells = {r['cell']: r['body']['reason'] for r in rows if r['kind']=='not_placed'}
        for p in placements:
            cell = p['cell']
            events = [r for r in rows if r['kind']=='eligible_print' and r['cell']==cell]
            shares = confirmed_shares(events, wire, market, p, stop)
            price, size = map(D, (p['body']['price'],p['body']['shares']))
            cells[cell] = dict(placement=utc(p['at']), shares=str(shares), unfilled=str(size-shares),
                               reserved_usd_at_cutoff=str(BUDGET), released_usd_at_cutoff='0',
                               paid_at_limit=str(shares*price), profit_if_wins=str(shares*(1-price)))
        assert len(cells)==8
        result[cid] = dict(cells=cells, segment_hashes=hashes,
                           prints=[[ref[0],ref[1],utc(w['recv_ns']),w['side'],w['price'],w['size']]
                                   for ref,w in sorted(wire.items())])
print(json.dumps(result, sort_keys=True, indent=2))
PY
```
