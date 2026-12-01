# C-11. 177 минут без записей о сделках и 31 последовательное BTC-окно

**26 августа 2026 года с 04:03 до 07:00 UTC в криптофайлах архива не было ни одного сообщения `last_trade_price`.** Котировки приходили во все 177 минут по 37–1 462 рынкам за минуту, по 6 245 различным рынкам за интервал. В 04:02 архив записал сделки по 26 рынкам. В 06:59 ещё поступали котировки по 92 рынкам при нуле записанных сделок. На 02:07 UTC 1 декабря час 07:00–08:00 за 26 августа оставался необработанным, поэтому 177 минут — нижняя граница. Причина пропуска и торговая активность на самой площадке остаются неизвестными. [Предыдущая проверка до 06:00](stale_crypto_aug26_0403.md)

В **31 последовательном пятиминутном BTC-окне** полностью отсутствуют строки целевого рынка в третью минуту окна, от 04:27 до 06:57 с шагом 5 минут. Предыдущая такая минута, 04:22, содержит строки. Для каждого целевого окна Gamma подтверждает приём заявок к началу и открытость до конца. В новом часе 06:00–07:00 у этих 12 рынков суммарно 1 530 строк стакана, по одному пустому минутному интервалу в каждом.

Число окон хотя бы с одной строкой по позициям от первой до пятой минуты — **31 / 31 / 0 / 28 / 31**. В 28 окнах пропущена только третья минута, ещё в трёх одновременно третья и четвёртая. На обеих контрольных датах для 19 сопоставимых окон со стартом с 04:25 по 05:55 UTC каждая из пяти минут содержала строки соответствующего BTC-рынка во всех 19 окнах.

| Дата | Проверенный интервал UTC | Минут с записью сделки / проверено | Рынков с записью сделки в отдельную минуту |
|---|---|---:|---:|
| 26 августа | 04:03–07:00 | 0 / 177 | 0 |
| 31 августа | 04:03–06:00 | 117 / 117 | 21–51 |
| 3 сентября | 04:03–06:00 | 117 / 117 | 18–56 |

Обе контрольные даты теперь полностью покрывают первые 117 минут пропуска. На момент среза их криптофайлы за 06:00–07:00 ещё не были запечатаны. В исходном криптофайле 26 августа за 06:00–07:00 учтены все 41 038 строк. Его SHA-256 по манифесту — `3c57a671e58e09b5d8302bbcaef8432805988dd211743dbe50431626a93bf83b`, SHA-256 локальной сжатой части — `ee494e20cb8b2f2ff35696242ba00ca9d5114b0f1b2d97b9a0a589f628a82ea6`. Команда сверяет исходные SHA и локальные файлы для всех семи часов. [Состав архива и происхождение поминутных масок](stale_coverage.md)

```sh
python3 - <<'PY'
from pathlib import Path
import gzip, hashlib, json

root = Path("latency/data/archive_compare/stale")
def sha(data):
    return hashlib.sha256(data).hexdigest()

proof, quote_counts, quoted = [], [], set()
for date, hours in [("2026-08-26", [4, 5, 6]), ("2026-08-31", [4, 5]), ("2026-09-03", [4, 5])]:
    trade_counts, empty, eligible = [], set(), set()
    for hour in hours:
        h = f"{date}T{hour:02d}"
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
        assert len(m["targets"]) == 12
        book_rows = 0
        for t in m["targets"]:
            assert t["acceptance_known"]
            cid = t["market"]["cid"].removeprefix("0x")
            start = t["start_ms"] // 60000 % 1440
            eligible.add(start)
            for j, counts in enumerate(s["btc"].get(cid, [[0, 0, 0]] * 5)):
                book_rows += counts[1]
                if not any(counts):
                    empty.add(start + j)
        for minute in range(60):
            bit = 1 << minute
            n = sum(bool(v[3] & bit) for v in p["markets"].values())
            if hour * 60 + minute < 243:
                if date == "2026-08-26" and minute == 2:
                    assert n == 26
                continue
            trade_counts.append(n)
            if date == "2026-08-26":
                books = {cid for cid, v in p["markets"].items() if v[2] & bit}
                quoted.update(books)
                quote_counts.append(len(books))
        if h == "2026-08-26T06":
            assert book_rows == 1530 and len(empty.intersection(range(360, 420))) == 12
    row = (len(trade_counts), sum(n > 0 for n in trade_counts), min(trade_counts), max(trade_counts))
    print(date, "minutes / with_trade / min_markets / max_markets", row)
    starts = set(range(265, 420 if date == "2026-08-26" else 360, 5))
    assert starts <= eligible
    positions = [sum(i + j not in empty for i in starts) for j in range(5)]
    print("BTC windows with data, by minute", positions)
    if date == "2026-08-26":
        assert row == (177, 0, 0, 0) and 262 not in empty
        assert positions == [31, 31, 0, 28, 31]
    else:
        assert row[:2] == (117, 117) and positions == [19] * 5
assert (len(quote_counts), min(quote_counts), max(quote_counts), len(quoted), quote_counts[-1]) == (177, 37, 1462, 6245, 92)
assert sha(("\n".join(proof) + "\n").encode()) == "d99c269e2d10957389ef35bf2c7167e4719209274622f8c68668d98f066a17b2"
PY
```
