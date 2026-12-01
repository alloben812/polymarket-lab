# C-10. Первая сохранённая часовая выборка после возобновления

За 18 августа 2026 года, 14:00–15:00 UTC, локальный файл содержит **646 452** строки по всем **95 рынкам**, предусмотренным каталогом для этого часа и даты окончания. В каждом рынке по одному начальному состоянию. Квитанция ссылается на 68 прочитанных диапазонов исходного файла `2026-08-18T14.crypto.parquet`. Сжатая запись занимает 20 276 666 байт.

| Тип строки | Количество |
|---|---:|
| Начальное состояние (`opening`) | 95 |
| Снимок стакана (`book`) | 2 015 |
| Лучшая пара цен (`best_bid_ask`) | 41 793 |
| Изменение цены или размера (`price_change`) | 602 549 |

Это вход для воспроизведения стратегии. Для дневного результата нужны остальные часы, покрывающие наблюдения по рынкам этой даты, проверка книги с шагом 5 секунд и расчёт исполнения с задержкой 2 секунды. Число решений, исполнений и прибыль по приведённым строкам пока не измерены. [Методика двухдневного повтора](semantic-2051.md)

## Проверка на Mac

Из корня репозитория команда читает локальный каталог, квитанцию и сжатую запись. Она независимо сопоставляет идентификаторы рынков и обеих сторон, затем пересчитывает строки после распаковки.

```sh
nice -n 14 latency/.venv/bin/python - <<'PY'
from collections import Counter
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from pathlib import Path
import gzip, json, sqlite3

home = Path("latency/data/lead3-archive/semantic-2051")
hour = "2026-08-18T14"
folder = home / "hours" / hour[:10]
note = json.loads((folder / (hour + ".json")).read_bytes())
receipt_hash = note.pop("receipt_sha256")
assert receipt_hash == sha256(json.dumps(note, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
assert receipt_hash == "fd05d96331597cdda8d7f23c00d0554a79963f24a1fce04996d4887a1f64c1b4"
assert note["hour"] == hour and note["file"] == hour + ".jsonl.gz"
tape = folder / note["file"]
with tape.open("rb") as source:
    assert file_digest(source, "sha256").hexdigest() == note["sha256"]
assert note["sha256"] == "aae548c3251df8a6c1b8a9efbe740d5c6b256c24408913b11b0760f314e9a582"

hour_ms = 3_600_000
start = int(datetime.fromisoformat(hour).replace(tzinfo=UTC).timestamp() * 1000)
day = start // (24 * hour_ms) * (24 * hour_ms)
bounds = json.loads((home / "bounds.json").read_bytes())
expected = {}
with sqlite3.connect((home / "catalog-v2.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as db:
    for (body,) in db.execute("SELECT body FROM markets WHERE end_ms >= ? AND end_ms < ?", (day, day + 24 * hour_ms)):
        market = json.loads(body)
        opening, close = market["end_ms"] - hour_ms, market["close_ms"]
        if close is None or opening < bounds["start_ms"] or not opening < close <= bounds["end_ms"]:
            continue
        if max(bounds["start_ms"], opening // hour_ms * hour_ms - hour_ms) <= start < close:
            expected[market["condition_id"].removeprefix("0x")] = set(market["tokens"])
assert expected == {cid: set(pair) for cid, pair in note["pairs"].items()}
counts, openings, seen = Counter(), Counter(), set()
with gzip.open(tape, "rb") as data:
    for line in data:
        cid, row = json.loads(line)
        seen.add(cid)
        kind = row["event_type"]
        counts[kind] += 1
        if kind == "opening":
            openings[cid] += 1
assert seen == set(expected) and openings == Counter(dict.fromkeys(expected, 1))
assert sum(counts.values()) == note["event_rows"]
print("markets", len(seen), "/", len(expected), "rows", sum(counts.values()), dict(sorted(counts.items())))
print("compressed_bytes", tape.stat().st_size, "source_ranges", note["archive"]["range_count"])
PY
```
