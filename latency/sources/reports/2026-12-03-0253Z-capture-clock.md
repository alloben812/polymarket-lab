# Единственное уменьшение времени в C5 перед голом Сент-Луиса

В сегменте `1796266200263` на 1 017 294 строки стакана приходится одно уменьшение местной отметки, на **3 мс**. Обе соседние строки — изменения цены в матче Counter-Strike Overtake — Elusive. Событие футбольной ленты STL–LAFC со счётом 1:0 пришло в 02:55:28.477 UTC, через 125,542 с после первой из этих строк.

| Строка с единицы | Токен | Приём Mac 3 декабря, UTC | Время площадки, UTC | Изменение уровня |
|---:|---|---|---|---|
| 341884 | Elusive | 02:53:22.935 | 02:53:22.659 | SELL 348,46 по $0,67 |
| 341885 | Overtake | 02:53:22.932 | 02:53:22.659 | BUY 180,49 по $0,46 |

Сокетный регистратор читает системное и монотонное время при получении полного сообщения. Для рыночной строки C5 сохраняет локальное системное время, округлённое вниз до миллисекунды, и метку площадки. Монотонной метки этой строки в C5 нет. Порог разрыва в регистраторе по обратному ходу составляет более 50 мс. В стакане одно подключение, 119 heartbeat и 1 017 174 рыночные строки. Правило первых реакций проверяет убывание времени по всему сегменту перед отбором рынка. Поэтому два контракта одного футбольного момента получили `capture_clock_reversal`. Даже при монотонном времени интервал от предыдущего показания реле составляет 65,128 с, больше протокольных 60 с. Время самого гола у источника отсутствует. [Приём кадров](../../market_capture.py) · [Запись C5](../watcher.py) · [Правило реакций](../first_reaction.py)

**Проверка системных часов.** У независимого спортивного регистратора в интервале [02:53:22.932, 02:53:22.936) UTC есть три разные пары показаний системных и монотонных часов. Вместе с ближайшими кадрами до и после интервал охватывает 02:53:22.918941–22.946035. Обе шкалы возрастают. Максимальное расхождение соседних приращений равно 1 125 нс, расхождение между концами интервала −500 нс. У регистратора датированных рынков соседние кадры в 02:53:22.921754 и 22.943741, между ними 21,987000 мс системного времени и 21,986209 мс монотонного. Два отдельных замера Mac около 02:50:49 и 03:00:05 UTC дали `step_ms=0` на протяжении каждой пробы. Эти наблюдения не подтверждают устойчивого скачка часов Mac. Причина инверсии и поведение часов между наблюдениями других регистраторов остаются неизвестными.

## Воспроизведение

Из корня репозитория, без внешних запросов. Код проверяет первичные строки и обе независимые пары часов. SHA-256 сырой книги — `d2201297e77c9a0ad8ac0f38ff021350b355802c09891767f5989da963a670f0`.

```sh
nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter
import gzip
import hashlib
import json
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.dated_records.spotify_gap_0832 import HOME, entries
from latency.postgame.capture import parse_segment, WIRE

def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()

def sample(rows):
    lo, hi = 1796266402932000000, 1796266402936000000
    before = after = None
    inside = []
    for wall, mono in rows:
        if wall < lo:
            before = (wall, mono)
        elif wall < hi:
            if not inside or inside[-1] != (wall, mono):
                inside.append((wall, mono))
        elif after is None:
            after = (wall, mono)
    pairs = [before, *inside, after]
    delta = [(v-u, n-m) for (u,m),(v,n) in zip(pairs, pairs[1:])]
    assert min(min(d) for d in delta)>0
    return pairs, max(abs(w-m) for w,m in delta), sum(w-m for w,m in delta)

with transfer_lock(DATA):
    p = DATA/"sources/1796266200263"
    labels = {tok: (m["slug"], s) for m in json.loads((p/"manifest.json").read_bytes())["markets"]
              for s,tok in m["tokens"].items()}
    kinds = Counter()
    bad = []
    prev = None
    assert sha(p/"book.jsonl.gz") == "d2201297e77c9a0ad8ac0f38ff021350b355802c09891767f5989da963a670f0"
    with gzip.open(p/"book.jsonl.gz","rb") as src:
        for i,line in enumerate(src,1):
            r = json.loads(line)
            event = r.get("e", {})
            here = (i, r["ms"], event.get("event_type"), labels.get(event.get("asset_id")), event.get("timestamp"))
            if prev and here[1] < prev[1]:
                bad.append((prev,here))
            kinds[r["t"]] += 1
            prev = here
    assert [r[0][0] for r in bad] == [341884]
    print(kinds, bad)
    facts = [r["f"] for r in map(json.loads, gzip.decompress((p/"sports.jsonl.gz").read_bytes()).splitlines())
             if r["t"]=="fact"]
    print({(f["event"], f["received_ms"], f["source_ms"], f["received_ms"]-f["previous_ms"]) for f in facts})
    sport = DATA/"postgame/segments/01796266380043120000.jsonl.zst"
    dated = HOME/"segments/01796266200014679000.jsonl.zst"
    assert sha(sport) == "4bae9bf1124802cdee8790fdf6ed862d6b41f4a102b343c97295cc2b711403f4"
    assert sha(dated) == "08cd319f99adf579c41c5a06b61e093244ef8993f3ed965a3a87c8ab54545ca8"
    for label, rows in [
        ("sport", ((r["recv_ns"],r["monotonic_ns"]) for r in parse_segment(sport) if r["kind"] in WIRE)),
        ("dated", ((w,m) for k,w,m,_ in entries(dated) if k in ("frame","heartbeat"))),
    ]:
        print(label, sample(rows))
    for n in (2993777, 2993778):
        d = json.loads((DATA/"mac-clock"/f"{n}.json").read_bytes())
        print(n, d["start_ms"], d["end_ms"], d["step_ms"])
PY
```
