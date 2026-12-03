# «Нью-Инглэнд» — «Филадельфия». Что было в стаканах при счёте 1:0

3 декабря 2026 года в **00:33:28.524 UTC** Mac получил промежуточный счёт 1:0. Это один сигнал табло Polymarket Sports с двумя привязанными рынками. Табло не сообщило время гола. Его предыдущее чтение состоялось в 00:33:00.378, за 28,146 с. Рыночная запись этого сегмента началась в 00:33:00.540, первые прямые стаканы по обоим исходам получены в 00:33:04.245. Стартовый участок между чтениями табло остался без подтверждённых котировок и сделок.

| Рынок и токен | Лучший спрос при сообщении, цена × доли | Лучшее предложение при сообщении, цена × доли | Предложение через 1,250 с, цена × доли | Первое изменение цены предложения после сообщения |
|---|---:|---:|---:|---|
| «Нью-Инглэнд победит», YES | $0,54 × 15 | $0,55 × 2 399 | $0,55 × 3 580,28 | $0,55 → $0,56 в 00:33:52.302 (+23,778 с) |
| «Филадельфия победит», NO | $0,80 × 40 | $0,81 × 2 234,80 | $0,81 × 2 234,80 | $0,81 → $0,82 в 00:33:44.900 (+16,376 с) |

Оба предложения подорожали в направлении счёта после его получения. По «Нью-Инглэнду» ещё до сообщения зафиксированы три сделки. Последней была покупка 5 NO по $0,46 в 00:33:25.840. Первая после сообщения — покупка 10,909091 YES по $0,55 в 00:33:50.929 (+22,405 с). По «Филадельфии» до сообщения прошла продажа 5,26 YES по $0,19 в 00:33:21.124. Первая после — покупка 6,157895 YES по тем же $0,19 в 00:33:58.203 (+29,679 с). Котировки «Филадельфии» в таблице относятся к NO, обе сделки — к YES.

Зафиксированное окно первой реакции заканчивается в 00:34:00.378, через 60 с после предыдущего чтения. Из-за пропуска в начале периода регламентная задержка первой цены и первой сделки относительно гола неизвестна. На момент модельного прихода заявки в 00:33:29.774 глубины каждого прямого предложения хватало для $50. Правило 4.4 не зарегистрировало ни одной бумажной покупки. Сегмент завершился в 00:43:01.235 UTC. [Воспроизведение из исходных файлов](madrid_1930.py)

```sh
set -o pipefail
latency/.venv/bin/python -m latency.sources.reports.madrid_1930 \
  --segment 1796257980177 --score 1796258008524 1 0 | shasum -a 256
# 3c4f8e69a0f9870ad275a56751aad5cbee9819a3eeb815441d2ce2d8ae59ae63
```

<details>
<summary>Первые наблюдаемые изменения и сделки после получения счёта</summary>

SHA-256 вывода — `aa9561a59d69ff0e2fcaa19576a77aea2b4b401f959eb3dab6d0a93a53188b6d`.

```sh
latency/.venv/bin/python - <<'PY'
from hashlib import sha256
from datetime import datetime, UTC
import gzip, io, json
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.first_reaction import Tape

folder=DATA/'sources'/'1796257980177'
raw=json.loads((folder.parent/'reduced'/(folder.name+'.json')).read_bytes())
with transfer_lock(DATA):
    buf=(folder/'book.jsonl.gz').read_bytes()
assert sha256(buf).hexdigest()==raw['files']['book.jsonl.gz']
manifest=(folder/'manifest.json').read_bytes()
assert sha256(manifest).hexdigest()==raw['manifest_sha256']
markets={m['condition_id']:m for m in json.loads(manifest)['markets']}
received=raw['facts'][0]['received_ms']
window_end=raw['facts'][0]['first_reaction']['window_end_ms']
side={}; tokens={}; quotes={}; prints={}; firstbook={}
for f in raw['facts']:
    m=markets[f['condition_id']];cid=m['slug'];side[cid]=f['outcome']
    for outcome,token in m['tokens'].items():tokens[token]=(cid,outcome)
    quotes[cid]=[];prints[cid]=[]
tape=Tape(set(tokens)); encoded=[t.encode() for t in tokens]
with gzip.GzipFile(fileobj=io.BytesIO(buf)) as stream:
    for line in stream:
        if not any(t in line for t in encoded):continue
        r=json.loads(line);ev=r.get('e',{});token=ev.get('asset_id')
        if token not in tokens:continue
        cid,outcome=tokens[token];ms=r['ms'];tape.accept(r);kind=ev['event_type']
        if kind=='last_trade_price':prints[cid].append((ms,outcome,ev['side'],ev['price'],ev['size']))
        if kind=='book':firstbook.setdefault((cid,outcome),ms)
        if outcome==side[cid] and token in tape.previous:
            bbo=tape.previous[token]
            if not quotes[cid] or bbo!=quotes[cid][-1][1]:quotes[cid].append((ms,bbo))
utc=lambda ms:datetime.fromtimestamp(ms/1000,UTC).strftime('%H:%M:%S.%f')[:12]
print('source interval, arrival, window_end',utc(raw['facts'][0]['previous_ms']),utc(received),utc(received+1250),utc(window_end))
for cid,events in quotes.items():
    base=next(q for ts,q in reversed(events) if ts<=received)
    post=next(((ts,q) for ts,q in events if ts>received and q[1]!=base[1]),None)
    change=(utc(post[0]),tuple(map(str,post[1])),post[0]-received) if post else None
    print(cid,'first direct book',utc(firstbook[cid,side[cid]]),'receipt bbo',tuple(map(str,base)),'first direct ask change',change)
    before=[p for p in prints[cid] if p[0]<=received];after=[p for p in prints[cid] if p[0]>received]
    for label,rows in [('last before',before[-1:]),('first after',after[:1])]:
        print(label,[(utc(x[0]),x[0]-received,*x[1:]) for x in rows])
    print('trade counts from previous read to receipt, then through window end, then later segment',len(before),sum(t[0]<=window_end for t in after),sum(t[0]>window_end for t in after))
PY
```

</details>
