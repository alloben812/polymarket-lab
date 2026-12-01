# Spotify после переключения подписки в 12:42 UTC, 1 декабря

**У всех 141 наблюдавшихся рынков Spotify прервалась непрерывная история стакана.** Рекордер сменил общее соединение, когда из каталога ушёл последний погодный рынок Нью-Йорка. Между последним подтверждённым приёмом и первым новым пакетом прошло 3,803339 с. Идентификаторы, стороны и токены всех 572 зарегистрированных рынков Spotify сохранились. У 431 рынка прямой снимок отсутствовал и перед разрывом, и после него.

В обеих сессиях наблюдались одни и те же 10 главных и 131 боковой рынок. В новой сессии первый валидный стакан YES появлялся вместе с первым прямым лучшим уровнем NO с размером. В 12:43 были получены 119 книг, все 141 вернулись к 12:43:08.591496. К срезу 13:00:00.014184 у четырёх боковых рынков произошла дополнительная потеря валидной глубины. Все 141 книги были валидны на срезе.

| Когда могут набраться непрерывные 48 часов, 3 декабря UTC | Перед переключением | На срезе 13:00 |
|---|---|---|
| У первого рынка | 12:10:04.623509 | 12:42:02.227486 |
| У всех 10 наблюдаемых главных | 12:11:11.125470 | 12:43:08.591496 |
| У всех 141 наблюдаемых | 12:41:53.289079 | 12:58:13.170049 |

Эти сроки предполагают непрерывную запись после среза. Историческое окно D3 по-прежнему отсчитывается от времени закрытия главного события. [Определение 48-часового покрытия](spotify_gap_0832.md)

## Проверка по запечатанным файлам

Команда из корня клона читает фиксированный каталог, семь сегментов до переключения и четыре после. Суммарный SHA-256 включает имена и хеши этих 12 файлов в указанном порядке. Метки времени относятся к получению на Mac.

```sh
latency/.venv/bin/python - <<'PY'
import gzip
import json
from hashlib import sha256
from latency.dated_records.spotify_gap_0832 import CATALOG, HOME, S, TWO_DAYS, audit_session, digest, stamp

start, restart, stop = 1796127002109202000, 1796128919860339000, 1796130000000000000
files = sorted(p for p in (HOME / "segments").glob("*.jsonl.zst")
               if start <= int(p.name.split(".")[0]) < stop)
manifest = "".join(f"{p.name} {digest(p)}\n" for p in [CATALOG, *files])
print("catalog + segments SHA256", sha256(manifest.encode()).hexdigest())
names = [p.name.split(".")[0] for p in files]
before = [n for n in names if int(n) < restart]
after = [n for n in names if int(n) >= restart]
assert (len(before), len(after)) == (7, 4)
roster = {m["condition_id"]: m for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
          if m["family"] == "spotify_wrapped"}
old = audit_session(before, roster, final_reason="catalog_changed")
new = audit_session(after, roster)
assert old.first_yes.keys() == old.known_since.keys() == new.first_yes.keys() == new.known_since.keys()
assert all(new.first_yes[c] == new.first_no[c] for c in new.first_yes)
print("last / first / gap ns / cutoff", stamp(old.confirmed), stamp(new.first_wire),
      new.first_wire - old.confirmed, stamp(new.confirmed))
at_1243 = 1796128980 * S
for role in ("headline", "side"):
    registered = {c for c, m in roster.items() if m["role"] == role}
    ids = registered & new.first_yes.keys()
    print(role, "registered / observed / seeded by 12:43 / later book loss",
          len(registered), len(ids), sum(new.first_yes[c] <= at_1243 for c in ids),
          len(ids & (new.losses.keys() | new.open_losses.keys())))
    print("first-to-last seed", stamp(min(new.first_yes[c] for c in ids)),
          stamp(max(new.first_yes[c] for c in ids)))
    for label, session in (("before", old), ("after", new)):
        times = [session.known_since[c] + TWO_DAYS for c in ids]
        print(label, "48h earliest / latest", stamp(min(times)), stamp(max(times)))
PY
```

Вывод на фиксированном срезе:

```text
catalog + segments SHA256 79ab6e936ea4fbd6b5a8f5f617aeea252335f6bc8ea6f7474d8a674d1edd48d1
last / first / gap ns / cutoff 2026-12-01T12:41:56.285699000Z 2026-12-01T12:42:00.089038000Z 3803339000 2026-12-01T13:00:00.014184000Z
headline registered / observed / seeded by 12:43 / later book loss 46 10 8 0
first-to-last seed 2026-12-01T12:42:02.227486000Z 2026-12-01T12:43:08.591496000Z
before 48h earliest / latest 2026-12-03T12:10:04.623509000Z 2026-12-03T12:11:11.125470000Z
after 48h earliest / latest 2026-12-03T12:42:02.227486000Z 2026-12-03T12:43:08.591496000Z
side registered / observed / seeded by 12:43 / later book loss 526 131 111 4
first-to-last seed 2026-12-01T12:42:02.227486000Z 2026-12-01T12:43:08.591496000Z
before 48h earliest / latest 2026-12-03T12:10:04.623509000Z 2026-12-03T12:41:53.289079000Z
after 48h earliest / latest 2026-12-03T12:42:02.227486000Z 2026-12-03T12:58:13.170049000Z
```
