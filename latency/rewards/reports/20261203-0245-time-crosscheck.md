# Три покупки YES по сроку TIME 10 декабря подтверждены двумя публичными лентами

В 02:45 UTC на рынке объявления «Человека года» TIME к 10 декабря прошли три покупки YES по $0,86. В рыночном WebSocket сохранены три разных отпечатка транзакций. В Data API сохранены три строки с тем же рынком, токеном, направлением, ценой и совокупным объёмом 50 долей ($43 до комиссии).

| Лента | Время по данным площадки, UTC | Доли |
|---|---|---|
| WebSocket, три разных отпечатка | 02:45:16.716, 02:45:17.088, 02:45:17.325 | 30, 10, 10 |
| Data API, строки 28, 29 и 30 в запечатанной минуте | 02:45:18 у всех трёх | 10, 30, 10 |

**Две строки по 10 долей в Data API совпадают во всех сохранённых полях.** Каждую встреченную строку нужно учесть один раз. Сопоставить отдельную строку из этой пары с конкретным отпечатком WS нельзя. Запись на 30 долей различима по размеру. Её метка Data API на 1,284 с позже метки WS. Отбор только в пределах одной секунды потерял бы эту покупку.

В минуту покупок этот контракт отсутствовал во всех трёх бумажных корзинах. Стратегия В выбрала соседние сроки — 8 и 9 декабря. По сроку 10 декабря ни одна стратегия не выставила заявку и не получила исполнение. [Стаканы до и после сделок](../../dated_records/time_dec10_prints_0245.md) · [Предыдущие две покупки по другим срокам](20261203-0122-time-prints.md)

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from datetime import datetime, UTC
from decimal import Decimal
from hashlib import sha256
import gzip
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.dated_records.spotify_gap_0832 import HOME as DATED, entries, path, universe
from latency.dated_records.time_release_dates_0039 import GAMMA
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import account_home
from latency.run import DATA

minute = 29937765
segment = path('01796265900026148000')
minute_file = HOME.parent / 'trades' / f'{minute}.json.zst'
with transfer_lock(DATA):
    assert sha256(segment.read_bytes()).hexdigest() == '6004b80d74a09566dd79083a5c521cf2b4d226ae11952e477cc6725180c65703'
    assert sha256(minute_file.read_bytes()).hexdigest() == '832bfc1fbbcf515f47ea53a5cfe658c012ef6106d27f5c8ae7df5fd3aa91ce4d'
    assert sha256(GAMMA.read_bytes()).hexdigest() == 'fb21e9bc85b509332145baf8593d713521505f5ce0557674d0a6c759613cd435'
    cards = json.loads(gzip.decompress(GAMMA.read_bytes()))[0]['event']['markets']
    deadlines = {m['conditionId']: m['groupItemTitle'] for m in cards}
    card, = [m for m in cards if m['id'] == '7549219']
    assert json.loads(card['outcomes']) == ['Yes', 'No']
    cid, token = card['conditionId'], json.loads(card['clobTokenIds'])[0]
    receipt = print_receipt(HOME.parent, minute)
    assert receipt['complete'] and receipt['bracket_older_s'] < 60*minute < 60*(minute+1) <= receipt['bracket_latest_s']
    api = [(i, r) for i, r in enumerate(receipt['rewarded_prints']) if r[1] == cid]
    assert len(api) == receipt['counts'][cid] == 3
    wire = []
    for kind, wall, _, payload in entries(segment):
        if kind == 'header':
            token_index = universe(DATED, payload).tokens[token]['i']
        if kind != 'frame' or wall // (60 * 10**9) != minute:
            continue
        for event in payload:
            if event[:2] == ['t', token_index]:
                _, _, venue, side, price, qty, _, ids = event
                wire.append((venue, side, Decimal(price), Decimal(qty), ids['transaction_hash']))
    assert len({r[4] for r in wire}) == len(wire) == 3
    api_seconds = {r[0] for _, r in api}
    second, = api_seconds
    assert all(r[2] == token for _, r in api)
    def values(row):
        return row[3], Decimal(str(row[4])), Decimal(str(row[5]))
    assert Counter(values(row) for _, row in api) == Counter(w[1:4] for w in wire)
    print('API time', datetime.fromtimestamp(second, UTC).isoformat(), 'sealed ms', receipt['sealed_at_ms'])
    print('counted API slots', [(i, row[5]) for i, row in api])
    print('wire: quantity, transaction fingerprint, API second minus WS milliseconds')
    for venue, side, price, qty, fingerprint in wire:
        print(qty, fingerprint, second*1000 - venue)
    for strategy in ('A', 'B', 'V'):
        with closing(read_only(account_home(HOME, strategy) / 'paper.sqlite')) as db:
            decision = unpack(db.execute('SELECT payload FROM decisions WHERE minute=?', (minute,)).fetchone()[0])
            records, audit = map(unpack, db.execute('SELECT records,audit FROM accounted WHERE minute=?', (minute,)).fetchone())
        selected = {row['cid'] for row in decision['rows']}
        assert cid not in selected and not any(e.get('cid') == cid for e in audit['inputs'])
        assert not records and audit['public_prints_available'] and audit['print_sealed_ms'] == receipt['sealed_at_ms']
        print(strategy, len(selected), 'selected TIME deadlines', sorted(deadlines[c] for c in selected & deadlines.keys()))
PY
```

SHA-256 вывода — `cd9b4f063463c08cb33064ec79f109437f1a74226ac3bc2482c2eb71de8be9d0`.
