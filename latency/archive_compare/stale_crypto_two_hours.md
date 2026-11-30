# C-11. Три окна BTC и 25 минут без сообщений о сделках в криптоархиве

31 августа 2026 года с **00:45:00 до 01:10:00 UTC** в полных криптофайлах не было ни одного сообщения `last_trade_price` по любому рынку. При этом во все 25 минут приходили снимки стакана, изменения уровней или лучшие цены. В отдельную минуту они охватывали от 112 до 3 632 рынков, за весь интервал — 5 395 различных рынков. В минуту перед интервалом, 00:44, архив записал сделки по 30 рынкам, в 01:10 — по 100.

| Дата, 00:00–02:00 UTC | Строк криптофайлов | Строк BTC в 24 открытых пятиминутных окнах | Минуты BTC со стаканом / со сделкой, из 120 | Минуты со сделкой любого крипторынка, из 120 |
|---|---:|---:|---:|---:|
| 26 августа | 17 144 160 | 3 218 618 | 120 / 120 | 120 |
| 31 августа | 13 436 218 | 2 490 898 | 117 / 95 | 95 |
| 3 сентября | 15 290 426 | 2 679 732 | 120 / 120 | 120 |

В трёх последовательных BTC-окнах 31 августа пропала **третья минута каждого окна**. Все строки в остальных четырёх минутах этих окон относятся к стакану. Начало приёма заявок и закрытие подтверждены Gamma по каждому целевому condition ID.

| Пустая минута UTC | Пять чисел строк целевого рынка по минутам | Другие крипторынки с котировками в пустую минуту | Приём заявок 30 августа UTC | Закрытие 31 августа UTC |
|---|---|---:|---|---|
| 00:52 | 122 / 10 / 0 / 18 / 11 | 276 | 00:59:10 | 00:56:25 |
| 00:57 | 50 / 7 / 0 / 18 / 11 | 249 | 01:02:57 | 01:00:54 |
| 01:02 | 32 / 6 / 0 / 25 / 41 | 340 | 01:09:00 | 01:06:25 |

Эти наблюдения разделяют пустые минуты конкретного рынка и отсутствие записанных сделок всей категории. В двух других датах контрольные криптофайлы содержат сделки во всех 25 соответствующих минутах. Для 31 августа независимая лента исполнений в этом срезе не проверена. Установить, совершались ли фактические сделки и где возникла пауза, по этим файлам нельзя. По всем категориям архива ранее был полностью проверен час 26 августа с 00:00 до 01:00. [Предыдущая сдача](stale_first_full_hour.md)

## Воспроизведение по запечатанным сводкам Mac

Код сверяет принадлежность каждой производной маски её криптофайлу и считает рынки по битам минут архивного приёма. Контрольный SHA-256 охватывает время каждой из шести партиций, SHA манифеста, исходного криптофайла, локальной сводки и масок по рынкам, в порядке таблицы. Показатели относятся к ревизии `2409b990b55e0ec107c0720a2d6ab54efac08c09`. [Схема показателей](stale_coverage.md) · [Архив и лицензия CC BY-NC 4.0](https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/2409b990b55e0ec107c0720a2d6ab54efac08c09/v3.1)

```sh
python3 - <<'PY'
import gzip, hashlib, json
from pathlib import Path
root = Path("latency/data/archive_compare/stale")
sha = lambda b: hashlib.sha256(b).hexdigest()
proof = []
for date in ("2026-08-26", "2026-08-31", "2026-09-03"):
    total = [0] * 4
    tape, quotes, seen = [], [], set()
    for hh in ("00", "01"):
        h = date+"T"+hh
        m = json.loads((root/"manifests"/(h+".json")).read_bytes())
        f, = [f for f in m["files"] if f["category"] == "crypto"]
        s = (root/"summaries"/h/"crypto.json").read_bytes()
        g = (root/"parts"/h/(f["file"]+".coverage.gz")).read_bytes()
        c, p = json.loads(s), json.loads(gzip.decompress(g))
        assert p["sha256"] == f["sha256"] and c["rows"] == f["rows"] and c["parts"] == 1
        assert len(m["targets"]) == 12 and all(t["acceptance_known"] for t in m["targets"])
        proof.append(",".join((h, m["manifest_sha256"], f["sha256"], sha(s), sha(g))))
        for minute in range(60):
            bit = 1 << minute
            tape.append(sum(bool(v[3] & bit) for v in p["markets"].values()))
            books = {cid for cid,v in p["markets"].items() if v[2] & bit}
            quotes.append(len(books))
            if 45 <= 60*int(hh)+minute < 70: seen.update(books)
        total[0] += c["rows"]
        for t in m["targets"]:
            cid = t["market"]["cid"][2:]
            data = c["btc"].get(cid, [[0,0,0]]*5)
            for i, row in enumerate(data):
                total[1] += sum(row); total[2] += row[1] > 0; total[3] += row[2] > 0
                if not any(row):
                    n = (t["start_ms"]//60000)%60+i; flag = 1 << n
                    peers = sum(bool(v[2] & flag) for k,v in p["markets"].items() if k != cid)
                    print("gap", t["slug"], f"{hh}:{n:02d}", [sum(v) for v in data], peers)
    print(date, total, "category trade minutes", sum(n>0 for n in tape))
    if date == "2026-08-31":
        assert [i for i,n in enumerate(tape) if not n] == list(range(45,70))
        print("surrounding trade markets", tape[44], tape[70], "book markets in gap",
              min(quotes[45:70]), max(quotes[45:70]), len(seen))
print("sha256", sha(("\n".join(proof)+"\n").encode()))
PY
```

```text
2026-08-26 [17144160, 3218618, 120, 120] category trade minutes 120
gap btc-updown-5m-1788137400 00:52 [122, 10, 0, 18, 11] 276
gap btc-updown-5m-1788137700 00:57 [50, 7, 0, 18, 11] 249
gap btc-updown-5m-1788138000 01:02 [32, 6, 0, 25, 41] 340
2026-08-31 [13436218, 2490898, 117, 95] category trade minutes 95
surrounding trade markets 30 100 book markets in gap 112 3632 5395
2026-09-03 [15290426, 2679732, 120, 120] category trade minutes 120
sha256 39649dd0d912718f9b2ae325defdd8cf754d7afb5bbdc74c687a9ac5b6aadc25
```
