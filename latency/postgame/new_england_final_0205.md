# Три рынка одного матча и момент финального счёта

В матче «Нью-Инглэнд» — «Филадельфия» сигнал стратегии 5.11 возник в разное время на трёх рынках. Так видно, какие пассивные заявки модель уже поставила к моменту получения финального счёта и могла ли она купить доли. Спортивная лента Polymarket передала на Mac счёт 2:1 в 01:59:22.660 UTC, а признак окончания матча с тем же счётом — в 02:05:47.763. Время финального свистка в источнике отсутствовало.

| Контракт и выбранная сторона | Постановка в модели, UTC | Относительно получения финального счёта |
|---|---|---:|
| Победа «Филадельфии», NO | 02:03:44.337535 | за 123,425465 с |
| Ничья, NO | 02:09:03.506092 | через 195,743092 с |
| Победа «Нью-Инглэнда», YES | 02:09:03.765605 | через 196,002605 с |

На каждом рынке модель выставила по одной заявке в восьми альтернативных вариантах счёта. У четырёх лимит был $0,990, у четырёх — $0,995. В каждом случае перед постановкой лучший спрос на выбранную сторону составлял $0,999, открытого предложения продать в прямом стакане не было. К границе запечатанной записи в 02:14:29.996029 UTC среди всех 24 бумажных заявок не было ни одного подтверждённого исполнения. Ни один из трёх контрактов к этой границе не получил расчёта в модели. [Реакция публичных котировок на счёт и финал](../sources/reports/2026-12-03-0159Z-new-england-philadelphia-final.md)

В 02:22:41 UTC рыночный WebSocket указал победивший исход по каждому из трёх контрактов. Во всех трёх случаях модель выбрала этот исход. Последовательно закрылись рынок победы «Филадельфии» (02:22:41.168147), ничьей (02:22:41.247096) и победы «Нью-Инглэнда» (02:22:41.300470). Все 24 заявки завершились с нулём купленных долей. В каждом варианте счёта освободились три резерва по $50, итого $150. В 02:28:26.028 UTC Mac получил подтверждение этих трёх исходов от Gamma. Карточки указали единое время закрытия 02:21:39 UTC. В 02:28:26.622508 модель окончательно рассчитала все 24 заявки. Торговый результат по матчу у каждого из восьми вариантов — $0.

Команда сверяет признаки счёта, исходы из рыночного канала и проводки по всем 24 заявкам до двух фиксированных границ записи.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import gzip
import io
import json
import sqlite3
import zstandard

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.first_fill import utc
from latency.run import DATA

root = DATA / 'postgame'
source = DATA / 'sources/1796263038353/sports.jsonl.gz'
cutoff = '01796264040026786000.jsonl.zst'
closing_segment = '01796264550014642000.jsonl.zst'
settlement_segment = '01796264880038039000.jsonl.zst'
event = 'mls-ner-phi-2026-12-02'
market_frames = [('01796263560000410000.jsonl.zst', 16188),
                 ('01796264010057267000.jsonl.zst', 12252)]

def matching_receipts(segment, expected_hash, kind, cids):
    compressed = (root / 'segments' / segment).read_bytes()
    assert sha256(compressed).hexdigest() == expected_hash
    receipts = {}
    marker = json.dumps(kind)
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(compressed)) as reader:
        for line in io.TextIOWrapper(reader):
            if marker not in line:
                continue
            receipt_ns, _, frame = json.loads(line)
            for update in frame:
                cid = update.get('condition_id')
                if cid in cids and update['kind'] == kind:
                    assert cid not in receipts
                    receipts[cid] = (receipt_ns, update)
    assert receipts.keys() == cids
    return receipts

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
    cids = {m['condition_id'] for m in markets}
    closures = matching_receipts(closing_segment,
        '99cc411fd314792fb7a430fbc79fb4aa33c43529f2ac29eea618fda72870a901', 'market_resolved', cids)
    settlements = matching_receipts(settlement_segment,
        'b096c2c310e2cc5a3f0d97da811a198972693a52dd68acf619051716b0cc867a', 'settlement', cids)
    released_by_cell = Counter()
    with closing(sqlite3.connect((root/'paper.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        limit, = db.execute('SELECT through FROM segments WHERE id=?', (cutoff,)).fetchone()
        end, = db.execute('SELECT through FROM segments WHERE id=?', (settlement_segment,)).fetchone()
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
            closure_ns, closure = closures[m['condition_id']]
            settled_ns, settlement = settlements[m['condition_id']]
            winner = closure['winning_asset_id']
            assert side == winner == settlement['winning_asset_id']
            rows = db.execute(
                'SELECT kind,cell,at_ns,body FROM audit WHERE cid=? AND segment<=? AND at_ns<=? ORDER BY seq',
                (m['condition_id'], settlement_segment, end))
            released = {}
            paid = set()
            for kind, cell, stamp, body in rows:
                data = json.loads(body)
                assert not (kind == 'eligible_print' and Decimal(data['fill']) > 0)
                if kind == 'settled':
                    assert stamp == settled_ns and data['winner'] == winner
                    assert settlement['closed_ms'] == data['closed_ms']
                    assert Decimal(data['known_shares']) == Decimal(data['known_pnl']) == 0
                    assert data['uncertain'] is False and cell not in paid
                    paid.add(cell)
                if kind == 'order_end':
                    assert stamp == closure_ns and data['reason'] == 'market_closed'
                    assert cell not in released and Decimal(data['filled']) == 0
                    assert Decimal(data['released']) == 50
                    released[cell] = Decimal(data['released'])
            assert paid == set(released) == {cell for _, cell, _, _ in orders}
            released_by_cell.update(released)
            print('closed', utc(closure_ns), 'matched winner', m['outcomes'][m['tokens'].index(winner)],
                  'unfilled', len(released), 'official close', utc(settlement['closed_ms']*10**6),
                  'Gamma received', utc(settlement['source_received_ms']*10**6), 'paid', utc(settled_ns))
        assert len(released_by_cell) == 8 and set(released_by_cell.values()) == {Decimal('150')}
        print('through', utc(end), 'released per account', sorted(released_by_cell.items()))
PY
```

SHA-256 вывода — `b8a234a683fd00a91d9f7170a6571ee5d192158ac4cb9aa3352b7fc911eec913`.
