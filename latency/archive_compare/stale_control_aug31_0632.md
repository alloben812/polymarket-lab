# C-11. Повторный пропуск торговых сообщений 31 августа в 06:32 UTC

В полностью прочитанном криптофайле **31 августа 2026 года** сообщения `last_trade_price` есть во всех минутах с 06:00 по 06:31 UTC, включая сделки по 25 рынкам в 06:31. **С 06:32 до 07:00 все 28 минут без единого такого сообщения**, хотя котировки приходили по 55–2 851 рынку в минуту, по 4 132 различным рынкам за интервал. Первая минута возобновления сообщений пока неизвестна. В этот же день ранее был ограниченный с двух сторон пропуск 00:45–01:10 UTC. [Первый пропуск 31 августа](stale_crypto_two_hours.md)

| Минута UTC | Рынков со стаканом | Рынков с сообщением о сделке |
|---|---:|---:|
| 06:30 | 1 897 | 29 |
| 06:31 | 1 567 | 25 |
| 06:32 | 354 | 0 |
| 06:33 | 212 | 0 |
| 06:59 | 130 | 0 |

С 06:32 до 07:00 в целевых BTC 5m записаны 823 строки, котировки есть в 24 из 28 минут. В 06:42, 06:47, 06:52 и 06:57 в целевом рынке нет ни одной строки. Это четыре последовательные третьи минуты своих пятиминутных окон. Публичные данные Gamma подтверждают открытость каждого целевого окна.

Для 26 августа на интервале 04:03–07:00 по-прежнему 0 из 177 минут с сообщениями о сделках. Для 31 августа теперь измерены те же 177 минут: 117 из 117 до 06:00 и 32 из 60 в следующем часу, всего **149 из 177**. Для 3 сентября после закрытия часа в 02:27 UTC 1 декабря получены **177 из 177**. В 06:32–07:00 сообщения о сделках есть во всех 28 минутах, по 22–44 рынкам в минуту. Целевой BTC также содержит и котировки, и записи о сделках во всех 28 минутах. В 06:42, 06:47, 06:52 и 06:57 у него соответственно 337, 344, 660 и 415 сообщений о сделках. Источник позволяет установить присутствие архивных сообщений. Причина пропуска и фактический оборот площадки в эти минуты остаются неизвестными. [Предыдущий срез с проверкой первых 117 минут на обеих контрольных датах](stale_crypto_aug26_through_0700.md)

Для четырёх конкретных BTC-рынков с началом в 06:40, 06:45, 06:50 и 06:55 проверены обе сохранённые базы C‑8. Совпадений по идентификаторам рынков в каталоге и страницах сделок — 0. Независимая торговая лента этих четырёх рынков в местной выборке C‑8 отсутствует.

## Локальный повтор для нового часа

Команда проверяет SHA-256 локальной части, принадлежность к исходному файлу и манифесту закреплённой ревизии, все 3 788 913 строк источника и поминутные маски. Сетевого доступа для повтора не требуется.

```sh
python3 - <<'PY'
import gzip, hashlib, json, sqlite3
from pathlib import Path

r = Path("latency/data/archive_compare/stale")
h = "2026-08-31T06"
m = json.loads((r / "manifests" / (h + ".json")).read_bytes())
f, = [f for f in m["files"] if f["category"] == "crypto"]
g = (r / "parts" / h / (f["file"] + ".coverage.gz")).read_bytes()
p = json.loads(gzip.decompress(g))
s_bytes = (r / "summaries" / h / "crypto.json").read_bytes()
s = json.loads(s_bytes)
assert m["revision"] == "2409b990b55e0ec107c0720a2d6ab54efac08c09"
assert p["manifest_sha256"] == m["manifest_sha256"] == "421417f15030391cd12939b43460d805250dd0f90cb0fdd90f214e589797b7ba"
assert p["sha256"] == f["sha256"] == "9877789bd3f004f3d7dfd7452fb229276adfbbf9dc2b65944261bb886a51639d"
assert hashlib.sha256(g).hexdigest() == "a42cf7fc988bc685b25c0429f4439d1d3920c0945c88c04fe5c8a1863531e547"
assert hashlib.sha256(s_bytes).hexdigest() == "c8d2af23595b7450843e4a53dd722b2228fdea0c3376087be3b86d5233b16cf2"
assert f["rows"] == p["input"] == p["inside"] == s["rows"] == 3788913 and s["parts"] == 1

seen, sizes = set(), []
for i in range(60):
    bit = 1 << i
    trades = sum(bool(rec[3] & bit) for rec in p["markets"].values())
    books = {k for k, rec in p["markets"].items() if rec[2] & bit}
    assert (trades > 0) == (i < 32) and (i != 31 or trades == 25)
    if i >= 32:
        seen.update(books)
        sizes.append(len(books))
    print(f"06:{i:02d}", len(books), trades)
assert (len(sizes), min(sizes), max(sizes), len(seen)) == (28, 55, 2851, 4132)
minutes = {}
assert len(m["targets"]) == 12
for t in m["targets"]:
    assert t["acceptance_known"]
    book = s["btc"].get(t["market"]["cid"].removeprefix("0x"), [[0, 0, 0]] * 5)
    for j, counts in enumerate(book):
        minutes[t["start_ms"] // 60000 % 60 + j] = counts
assert set(minutes) == set(range(60))
assert [i for i in range(60) if not any(minutes[i])] == [42, 47, 52, 57]
assert sum(sum(minutes[i]) for i in range(32, 60)) == 823
assert sum(minutes[i][1] > 0 for i in range(32, 60)) == 24
ids = [t["market"]["cid"] for t in m["targets"] if t["start_ms"] // 60000 % 60 in (40,45,50,55)]
assert len(set(ids)) == 4
for name, tables in [("state.sqlite", ["markets", "pages"]), ("full.sqlite", ["pages"])]:
    path = Path("latency/data/tape_sweep") / name
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for table in tables:
            count, = db.execute(f"SELECT count(*) FROM {table} WHERE cid IN (?,?,?,?)", ids).fetchone()
            assert count == 0

# Complete the September control with all three sealed hours on the same grid.
proof, minute_trades, exact = [], {}, {}
for hour in (4, 5, 6):
    h = f"2026-09-03T{hour:02}"
    mf = (r / "manifests" / (h + ".json")).read_bytes()
    m = json.loads(mf)
    src, = [v for v in m["files"] if v["category"] == "crypto"]
    part = (r / "parts" / h / (src["file"] + ".coverage.gz")).read_bytes()
    summary = (r / "summaries" / h / "crypto.json").read_bytes()
    s, p = json.loads(summary), json.loads(gzip.decompress(part))
    assert p["sha256"] == src["sha256"] and p["manifest_sha256"] == m["manifest_sha256"]
    assert src["rows"] == s["rows"] == p["input"] == p["inside"] and s["parts"] == 1
    sha = lambda b: hashlib.sha256(b).hexdigest()
    proof.append(" ".join([h, src["sha256"], sha(mf), sha(summary), sha(part)]))
    for k in range(60):
        minute = 60 * hour + k
        if minute >= 243:
            minute_trades[minute] = sum(bool(v[3] & (1 << k)) for v in p["markets"].values())
    if hour == 6:
        assert p["input"] == 7527466 and len(m["targets"]) == 12
        for t in m["targets"]:
            assert t["acceptance_known"]
            first = t["start_ms"] // 60000 % 60
            for j, v in enumerate(s["btc"].get(t["market"]["cid"][2:], [[0, 0, 0]] * 5)):
                exact[first+j] = v
assert set(minute_trades) == set(range(243, 420)) and min(minute_trades.values()) > 0
last28 = [minute_trades[k] for k in range(392, 420)]
assert (min(last28), max(last28)) == (22, 44)
assert all(exact[k][1] and exact[k][2] for k in range(32, 60))
assert [exact[k][2] for k in (42, 47, 52, 57)] == [337, 344, 660, 415]
assert sha(("\n".join(proof) + "\n").encode()) == "11fda5f6c256ada376b83c4dfe611762b8a77f7716621eae3badfc359ea43245"
PY
```
