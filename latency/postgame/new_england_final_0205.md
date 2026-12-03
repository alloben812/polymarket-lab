# Три рынка одного матча и момент финального счёта

В матче «Нью-Инглэнд» — «Филадельфия» сигнал стратегии 5.11 возник в разное время на трёх рынках. Так видно, какие пассивные заявки модель уже поставила к моменту получения финального счёта и могла ли она купить доли. Спортивная лента Polymarket передала на Mac счёт 2:1 в 01:59:22.660 UTC, а признак окончания матча с тем же счётом — в 02:05:47.763. Время финального свистка в источнике отсутствовало.

| Контракт и выбранная сторона | Постановка в модели, UTC | Относительно получения финального счёта |
|---|---|---:|
| Победа «Филадельфии», NO | 02:03:44.337535 | за 123,425465 с |
| Ничья, NO | 02:09:03.506092 | через 195,743092 с |
| Победа «Нью-Инглэнда», YES | 02:09:03.765605 | через 196,002605 с |

На каждом рынке модель выставила по одной заявке в восьми альтернативных вариантах счёта. У четырёх лимит был $0,990, у четырёх — $0,995. В каждом случае перед постановкой лучший спрос на выбранную сторону составлял $0,999, открытого предложения продать в прямом стакане не было. К границе запечатанной записи в 02:14:29.996029 UTC среди всех 24 бумажных заявок не было ни одного подтверждённого исполнения. Ни один из трёх контрактов к этой границе не получил расчёта в модели. [Реакция публичных котировок на счёт и финал](../sources/reports/2026-12-03-0159Z-new-england-philadelphia-final.md)

Команда читает запечатанные карточки всех трёх рынков и признаки счёта, находит заявки по идентификатору контракта, проверяет их сторону и состояние до фиксированного конца записи.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from decimal import Decimal
import gzip
import json
import sqlite3
import zstandard

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.first_fill import utc
from latency.run import DATA

root = DATA / 'postgame'
source = DATA / 'sources/1796263038353/sports.jsonl.gz'
cutoff = '01796264040026786000.jsonl.zst'
event = 'mls-ner-phi-2026-12-02'
market_frames = [('01796263560000410000.jsonl.zst', 16188),
                 ('01796264010057267000.jsonl.zst', 12252)]
with transfer_lock(DATA):
    with gzip.open(source, 'rt') as stream:
        facts = [r['f'] for r in map(json.loads, stream)
                 if r['t'] == 'fact' and r['f']['event'] == event]
    assert {f['key'] for f in facts} == {'90123940/(2, 1)/False', '90123940/(2, 1)/True'}
    final, = {f['received_ms'] * 1_000_000 for f in facts if f['final']}
    markets = []
    for name, row in market_frames:
        with (root / 'segments' / name).open('rb') as f:
            with zstandard.ZstdDecompressor().stream_reader(f) as reader:
                frame = json.loads(reader.read().splitlines()[row])
        markets.extend(m for m in frame[2] if m.get('kind') == 'market' and m.get('event_slug') == event)
    assert len({m['condition_id'] for m in markets}) == len(markets) == 3
    with closing(sqlite3.connect((root/'paper.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        limit, = db.execute('SELECT through FROM segments WHERE id=?', (cutoff,)).fetchone()
        print('final', utc(final), 'through', utc(limit))
        for m in sorted(markets, key=lambda m: m['slug']):
            events = [(kind, cell, ns, json.loads(body)) for kind, cell, ns, body in db.execute(
                'SELECT kind,cell,at_ns,body FROM audit WHERE cid=? AND segment<=? AND at_ns<=? ORDER BY seq',
                (m['condition_id'], cutoff, limit))]
            orders = [e for e in events if e[0] == 'placed']
            times = {ns for _, _, ns, _ in orders}
            ns, = times
            side, = {b['side'] for _, _, _, b in orders}
            assert len({c for _, c, _, _ in orders}) == len(orders) == 8
            assert all(b['ask'] is None and b['bid'] == 9990 for _, _, _, b in orders)
            counts = Counter(b['price'] for _, _, _, b in orders)
            assert counts == {'0.990': 4, '0.995': 4}
            assert not any((k == 'eligible_print' and Decimal(b['fill']) > 0) or k == 'settled'
                           for k, _, _, b in events)
            print(m['slug'], m['outcomes'][m['tokens'].index(side)], utc(ns),
                  Decimal(ns-final)/10**9, sorted(counts.items()))
PY
```

SHA-256 вывода — `4b42e5a3a6d7948883c0529f820ce48d7b1a2c75e93de71a19ad3c0bb21046c1`.
