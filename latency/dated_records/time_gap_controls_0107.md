# Во время двух пауз в датированной записи на Mac продолжал поступать поток BTC

3 декабря 2026 г. регистратор годовых рынков дважды переподключился. По технической BTC-подписке в обоих интервалах этот же Mac получал сообщения Polymarket и сделки Binance. Установить по ним цену или объём на рынке TIME во время паузы нельзя.

| Причина в датированной записи | Последнее и следующее подтверждённые сообщения, UTC | Длительность | Рыночные сообщения в независимой BTC-подписке | Сделки Binance | Первый и последний ID Binance |
|---|---|---:|---:|---:|---|
| Проверка часов приёма или тишины | 01:07:33.968096 – 01:07:37.550728 | 3,582632 с | 914 | 141 | 6 944 297 210 – 6 944 297 350 |
| Смена каталога | 01:09:31.928564 – 01:09:35.784909 | 3,856345 с | 2 738 | 208 | 6 944 304 762 – 6 944 304 969 |

В каждом интервале идентификаторы Binance образуют непрерывный ряд. Регистратор BTC не записал меток разрыва или переподключения внутри этих интервалов. Причина первой паузы в датированном регистраторе остаётся неизвестной. Для сопоставления взяты только целые миллисекунды локального времени приёма строго внутри границ из `latency/data/dated-records/recorder/gaps.jsonl`.

### Воспроизведение

Команда читает две запечатанные минуты и выводит SHA-256 файлов, количество сообщений, крайние времена приёма в миллисекундах, крайние ID и число уникальных сделок. SHA-256 в порядке минут — `ce0d9ccfc70a825ce753cba19308cb76f5387cf3c3b1c69f3e2ee4eb8a767df4` и `56842a3e520284bb7ced208b537d634861d36393f194f95c9d23cf87c77ead83`.

```sh
nice -n 10 latency/.venv/bin/python - <<'PY'
from hashlib import file_digest
import json
from latency.run import DATA
from latency.book_gate.part_b_net import transfer_lock
from latency.forward_paper.minute_io import read_minute

controls = [
    (1796260053968096000, 1796260057550728000),
    (1796260171928564000, 1796260175784909000),
]
with transfer_lock(DATA):
    for start, end in controls:
        first, stop = (start + 999999) // 1000000, end // 1000000
        assert first // 60000 == (stop - 1) // 60000
        path, = (DATA / 'forward-paper/raw').glob(f'{first // 60000}.*.jsonl.zst')
        with path.open('rb') as f:
            digest = file_digest(f, 'sha256').hexdigest()
        entries = {'market': [], 'binance': []}
        ids, notices = [], []
        with read_minute(path) as stream:
            for line in stream:
                obj = json.loads(line)
                t, kind = obj['ts_ms'], obj['type']
                if first <= t < stop:
                    if kind in entries:
                        entries[kind].append(t)
                    if kind == 'binance':
                        ids.append(obj['data']['t'])
                    if kind in ('connect', 'disconnect', 'gap'):
                        notices.append([t, kind])
        spans = {k: [len(v), min(v), max(v)] if v else [0, None, None]
                 for k, v in entries.items()}
        print(path.name, digest, spans, [min(ids), max(ids), len(set(ids))] if ids else [], notices)
PY
```
