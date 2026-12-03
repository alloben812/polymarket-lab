# «Нью-Инглэнд» — «Филадельфия». Оба рынка изменили цены до получения счёта 1:1

Mac получил счёт 1:1 в 00:44:57.194 UTC 3 декабря, через 49,746 с после предыдущего чтения табло. За этот интервал лучшие цены спроса и предложения на двух рынках изменились, прошли сделки. У обоих контрактов предложение на момент получения счёта уже стоило дороже, чем при предыдущем чтении. Табло Polymarket Sports не передало время гола. В протоколе это одно наблюдение с двумя контрактами. Бумажных покупок по правилу 4.4 было ноль. [Предыдущее изменение счёта на 1:0](2026-12-03-0033Z-new-england-philadelphia.md)

| Событие после предыдущего чтения табло | «Нью-Инглэнд победит», NO | «Филадельфия победит», YES |
|---|---|---|
| Первая зарегистрированная смена лучшей котировки | Бид $0,63 → $0,64, за 45,011 с до сообщения | Бид $0,31 → $0,32, за 33,347 с до сообщения |
| Первая зарегистрированная сделка | Продажа 108,55 NO по $0,64, за 45,054 с | Покупка 20 YES по $0,35, за 29,104 с |
| Первое изменение цены предложения | $0,67 → $0,68, за 44,073 с | $0,36 → $0,35, за 32,859 с |
| Лучший спрос / предложение при получении и через 1,250 с | $0,70 / $0,71 | $0,37 / $0,38 |

По старой цене предложения купить при получении сообщения уже было нельзя. Размер лучших предложений в этот момент и при модельном приходе заявки неизвестен. Первый последующий согласованный снимок показал 30 NO по $0,72 у «Нью-Инглэнда» через 11,313 с после сообщения и 47,52 YES по $0,38 у «Филадельфии» через 132,392 с. Эти поздние размеры нельзя подставить в оценку покупки по более ранней цене. Опережение относительно момента самого гола остаётся неизвестным.

```sh
set -o pipefail
latency/.venv/bin/python -m latency.sources.reports.madrid_1930 \
  --segment 1796258610771 --score 1796258697194 1 1 | shasum -a 256
# ce521dc03a1f2ece9b56e4452ba382cd42cec70e5da1b9fd99949e2d02dfe502  -
```

<details>
<summary>Восстановление предложения и первой согласованной глубины</summary>

SHA-256 вывода `edc2d73165544a01bf3e11f7976d94d052fe4e1bc36e871a5b83d4d4f9d1605d`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import gzip, io, json
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import top, update
from latency.sources.first_reaction import Tape

folder = DATA / 'sources/1796258610771'
sealed = json.loads((folder.parent/'reduced/1796258610771.json').read_bytes())
with transfer_lock(DATA):
    manifest = (folder/'manifest.json').read_bytes()
    blob = (folder/'book.jsonl.gz').read_bytes()
assert sha256(manifest).hexdigest() == sealed['manifest_sha256']
assert sha256(blob).hexdigest() == sealed['files']['book.jsonl.gz']
markets = {r['condition_id']:r for r in json.loads(manifest)['markets']}
facts = {f['token']:f for f in sealed['facts']}
assert len(facts)==2 and all(f['key'].endswith('/(1, 1)/False') for f in facts.values())
start, received = 1796258647448, 1796258697194
stop = received + 1250
tokens = set(facts)
keys = [t.encode() for t in tokens]
tape = Tape(tokens)
books = {t:{'bid':{},'ask':{}} for t in tokens}
history = defaultdict(list)
with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
    for line in stream:
        if not any(t in line for t in keys) and b'"gap"' not in line and b'"segment"' not in line:
            continue
        row = json.loads(line); ms=row['ms']; kind=row['t']
        if kind in ('gap','segment'):
            assert ms < start
            tape.accept(row)
            continue
        event=row.get('e',{}); t=event.get('asset_id')
        if t not in tokens or event['event_type'] not in ('book','price_change','best_bid_ask'):
            continue
        tape.accept(row)
        b=books[t]
        if event['event_type'] != 'best_bid_ask':
            update(b,event)
        bbo=tape.previous.get(t)
        if bbo is None or None in bbo: continue
        sizes = (b['bid'].get(bbo[0]), b['ask'].get(bbo[1])) if t in tape.books and top(b)==bbo else None
        history[t].append((ms,bbo,sizes))
assert not tape.clock_reversal
for t,fact in facts.items():
    states=history[t]
    base=next(row for row in reversed(states) if row[0] <= start)
    first_ask=next((row for row in states if start<row[0]<=received and row[1][1]!=base[1][1]),None)
    before=[row for row in states if start<row[0]<=received]
    at=next(row for row in reversed(states) if row[0]<=received)
    arrival=next(row for row in reversed(states) if row[0]<=stop)
    fresh=next((row for row in states if row[0]>stop and row[2] is not None),None)
    print(markets[fact['condition_id']]['slug'],fact['outcome'])
    for name,row in [('previous',base),('first_ask_change',first_ask),('receipt',at),('arrival',arrival),('first_depth_after_arrival',fresh)]:
        print(name,row)
    print('range_of_asks_before_receipt',min(r[1][1] for r in before),max(r[1][1] for r in before))
PY
```

</details>
