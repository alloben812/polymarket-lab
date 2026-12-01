# C-11. 117 минут без сообщений о сделках в криптоархиве 26 августа

**С 04:03 до 06:00 UTC 26 августа 2026 года в двух полностью прочитанных криптофайлах нет ни одного сообщения `last_trade_price` ни у одного рынка.** В каждую из 117 минут поступали сообщения стакана (`book`, `price_change` или `best_bid_ask`) по 37–1 462 рынкам. Всего за интервал наблюдались котировки 6 046 различных рынков. В предыдущую минуту, 04:02, сделки были записаны по 26 рынкам. Обработанная запись этой даты заканчивается в 06:00 UTC. Минута возобновления сообщений о сделках остаётся неизвестной. 117 минут — нижняя граница длительности.

| Минута архивного приёма UTC, 26 августа | Рынков со стаканом | Рынков с сообщением о сделке |
|---|---:|---:|
| 04:01 | 1 830 | 37 |
| 04:02 | 1 270 | 26 |
| 04:03 | 210 | 0 |
| 04:59 | 117 | 0 |
| 05:00 | 127 | 0 |
| 05:59 | 120 | 0 |

В 05:00–06:00 у всех 12 целевых пятиминутных BTC-рынков отсутствуют строки в третью минуту их окна. Ещё одна пустая минута — 05:23. Для каждого окна Gamma подтверждает приём заявок к началу и закрытие после конца окна. Эти данные характеризуют покрытие криптофайлов. Для проверки фактической торговой активности нужна независимая лента за тот же интервал. Причина отсутствия архивных сообщений остаётся неизвестной. Ранее на другой дате, 31 августа, уже были найдены 25 минут без таких сообщений. [Предыдущее сравнение](stale_crypto_two_hours.md)

| Дата UTC | Час | Строк во всём crypto | Минут со стаканом / со сделкой любого рынка | Строк целевых BTC | Минут с любой строкой / с сообщением о сделке BTC |
|---|---|---:|---:|---:|---:|
| 26 августа | 04–05 | 433 305 | 60 / 3 | 53 218 | 42 / 3 |
| 26 августа | 05–06 | 42 331 | 60 / 0 | 1 573 | 47 / 0 |
| 31 августа | 04–05 | 7 796 041 | 60 / 60 | 1 309 809 | 60 / 60 |
| 3 сентября | 04–05 | 6 354 795 | 60 / 60 | 1 094 084 | 60 / 60 |

В срезе на 1 декабря, 01:40 UTC, все три даты имеют полные криптофайлы за 00:00–05:00 UTC. Для первых 57 минут пропуска, 04:03–05:00, доступны обе контрольные даты. На каждой из них в каждую из 57 минут записаны сделки. Час 05:00–06:00 обработан только за 26 августа. Для показателей по всем категориям архива полностью проверен час 00:00–01:00 за 26 августа.

## Воспроизведение на запечатанных файлах Mac

Закреплённая ревизия архива — `2409b990b55e0ec107c0720a2d6ab54efac08c09`. Первые SHA-256 ниже принадлежат исходным Parquet по манифесту. Вторые — фактическим сжатым локальным маскам, где для каждого рынка отдельно отмечены минуты котировок и сделок. [Метод, происхождение и лицензия](stale_coverage.md)

| Раздел UTC | Криптофайл, SHA-256 | Локальная часть coverage.gz, SHA-256 |
|---|---|---|
| 26 августа 04 | `cf7c1d0bc9272f4dabccbd4f78a600adaca4ac84a4e01414dc9b7701278280b7` | `e8d65240bfa4e3a3e5ac2480e74b8c78d7d16263c211825fa9ab269130b9a71a` |
| 26 августа 05 | `a552bb4b286687143eb8315c98e5220e7472ac9fcc5fcf1d72f5f2fcb8259f5f` | `f191716fdbe345da7a6acb2cbb8b8241a74c6238f798615cfc3c3054494750b2` |
| 31 августа 04 | `3d734218cbe466fc71d37dbde1e264e1c2400cc5c055042f2713591284f901b9` | `202d4d8f0e453c6d8c362c1c9ffaf2be37983fe70f46c139a5a650a0eb5c79ff` |
| 3 сентября 04 | `7248e3b2ee4b8fd84def49bde28596e364109791b0061168f458361058a2b45d` | `fdbc49b46f3e3f1fbbc2b4a982b0d7f4458d8d4ac6d8c90a7b304171096b82c2` |

Команда из корня клона выводит число рынков со сделкой и стаканом для каждой минуты, BTC-минуты без строк и часовые суммы. Последняя проверка связывает исходные SHA-256 с локальными файлами манифестов, сводок и масок четырёх часов.

```sh
python3 - <<'PY'
import gzip, hashlib, json
from pathlib import Path

root = Path("latency/data/archive_compare/stale")
def sha(data):
    return hashlib.sha256(data).hexdigest()

proof, gap_books, union = [], [], set()
for h in ("2026-08-26T04", "2026-08-26T05", "2026-08-31T04", "2026-09-03T04"):
    manifest = (root / "manifests" / (h + ".json")).read_bytes()
    m = json.loads(manifest)
    f, = [f for f in m["files"] if f["category"] == "crypto"]
    summary = (root / "summaries" / h / "crypto.json").read_bytes()
    part = (root / "parts" / h / (f["file"] + ".coverage.gz")).read_bytes()
    s, p = json.loads(summary), json.loads(gzip.decompress(part))
    assert m["revision"] == "2409b990b55e0ec107c0720a2d6ab54efac08c09"
    assert p["sha256"] == f["sha256"] and p["manifest_sha256"] == m["manifest_sha256"]
    assert p["input"] == p["inside"] == s["rows"] == f["rows"] and s["parts"] == 1
    proof.append(" ".join([h, f["sha256"], sha(manifest), sha(summary), sha(part)]))

    trade_minutes = []
    for minute in range(60):
        bit = 1 << minute
        books = {cid for cid, v in p["markets"].items() if v[2] & bit}
        trades = sum(bool(v[3] & bit) for v in p["markets"].values())
        print(f"{h}:{minute:02} book_markets={len(books)} trade_markets={trades}")
        if trades:
            trade_minutes.append(minute)
        if h == "2026-08-26T05" or h == "2026-08-26T04" and minute >= 3:
            assert trades == 0 and books
            union.update(books)
            gap_books.append(len(books))
    expected = {"2026-08-26T04": [0, 1, 2], "2026-08-26T05": []}
    assert trade_minutes == expected.get(h, list(range(60)))

    rows = present = with_trade = 0
    empty = []
    assert len(m["targets"]) == 12
    for target in m["targets"]:
        assert target["acceptance_known"]
        cid = target["market"]["cid"].removeprefix("0x")
        for j, v in enumerate(s["btc"].get(cid, [[0, 0, 0]] * 5)):
            rows += sum(v)
            present += any(v)
            with_trade += v[2] > 0
            if not any(v):
                empty.append((target["start_ms"] // 60000) % 60 + j)
    print("hour", h, s["rows"], len(trade_minutes), rows, present, with_trade, "BTC empty", sorted(empty))
assert (len(gap_books), min(gap_books), max(gap_books), len(union)) == (117, 37, 1462, 6046)
assert sha(("\n".join(proof) + "\n").encode()) == "1fa37852977f8dd7d517e8c0363b78fdf76c27b3fcd8cbb98b0e8130f7634216"
PY
```
