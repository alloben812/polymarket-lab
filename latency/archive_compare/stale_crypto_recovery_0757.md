# C-11. Архив вновь записал сделки в 07:57 UTC 26 августа

**В криптофайлах 26 августа 2026 года точно 234 полные минуты подряд без сообщений `last_trade_price`, с 04:03 по 07:56 UTC включительно.** В предыдущую минуту, 04:02, они были у 26 рынков. В первую следующую минуту, 07:57, они были у 89 рынков. Минуты определены по времени архивного приёма. Более точное время первой сделки из минутных масок получить нельзя. Стакан обновлялся во все 234 минуты по 37–1 462 рынкам в минуту и по 6 494 различным рынкам за весь интервал. Фактическую торговую активность площадки во время пропуска по этим файлам установить нельзя. [Предыдущая нижняя граница 177 минут](stale_crypto_aug26_through_0700.md)

| 26 августа, UTC | Рынки со стаканом | Рынки с сообщением о сделке | Целевой BTC, строки стакана | Целевой BTC, сообщения о сделке |
|---|---:|---:|---:|---:|
| 04:02 | 1 270 | 26 | 3 376 | 55 |
| 04:03 | 210 | 0 | 12 | 0 |
| 07:56 | 380 | 0 | 56 | 0 |
| 07:57 | 2 546 | 89 | 15 776 | 220 |
| 07:58 | 2 429 | 79 | 23 325 | 310 |

У **40 последовательных** BTC-окон с подтверждённым временем приёма заявок третья минута пуста, от 04:27 до 07:42 с шагом пять минут. По позициям 1–5 окна строки присутствовали в **40 / 40 / 0 / 37 / 40** случаях. В 07:47 и 07:52, в третьи минуты следующих окон, появилась одна и две строки стакана соответственно. В первые две такие минуты записи о сделках ещё отсутствовали.

**31 августа:** подтверждены минимум 88 минут без сообщений о сделках, с 06:32 до 08:00 UTC. В 07:59 были котировки по 83 рынкам. В 16 последовательных BTC-окнах от 06:42 до 07:57 третья минута пуста, покрытие по позициям — **16 / 16 / 0 / 14 / 16**. Час 08:00–09:00 за эту дату на момент проверки ещё не запечатан. За 3 сентября ранее полностью проверен сопоставимый интервал 04:03–07:00, сообщения о сделках были во всех 177 минутах. [Сверка трёх дат](stale_control_aug31_0632.md)

## Повтор по завершённым локальным файлам

| Дата и новый час | Строк во всём crypto | SHA-256 исходного криптофайла по манифесту | SHA-256 локальной сжатой маски |
|---|---:|---|---|
| 26 августа 07 | 367 330 | `8dbe7956d6a65ef40b107d44edcf9b9a5f50064131f6f3dd28064a5585ed5c8d` | `c6891fc919b2c5ac769b45fea9fae08e517f766c06f31d133eed9ccb9f1b2eeb` |
| 31 августа 07 | 35 213 | `2f9fffed0274c977d0ced430994afdb991775e83eb130a6a6bbb5a186601e153` | `a2035bafc28b73636c5b3aa1703ea167648a2d6e934457859c7ab953058a8266` |

Команда из корня клона печатает поминутные значения. Итоговый SHA-256 связывает шесть часовых манифестов, хеши исходных криптофайлов, запечатанные сводки и сжатые маски. [Метод и единицы измерения](stale_coverage.md)

```sh
python3 - <<'PY'
from pathlib import Path
import gzip, hashlib, json

r = Path("latency/data/archive_compare/stale")
def sha(b):
    return hashlib.sha256(b).hexdigest()
proof = []
for day, hours, start, end in [("2026-08-26", (4,5,6,7), 243,477), ("2026-08-31", (6,7), 392,480)]:
    counts, book_counts, seen, btc, eligible = {}, [], set(), {}, set()
    for hour in hours:
        h = f"{day}T{hour:02}"
        mf = (r / "manifests" / (h + ".json")).read_bytes()
        m = json.loads(mf)
        src, = [f for f in m["files"] if f["category"] == "crypto"]
        sm = (r / "summaries" / h / "crypto.json").read_bytes()
        mask = (r / "parts" / h / (src["file"] + ".coverage.gz")).read_bytes()
        s, p = json.loads(sm), json.loads(gzip.decompress(mask))
        assert m["revision"] == "2409b990b55e0ec107c0720a2d6ab54efac08c09"
        assert p["sha256"] == src["sha256"] and p["manifest_sha256"] == m["manifest_sha256"]
        assert src["rows"] == s["rows"] == p["input"] == p["inside"] and s["parts"] == 1
        proof.append(" ".join([h, src["sha256"], sha(mf), sha(sm), sha(mask)]))
        assert len(m["targets"]) == 12
        for t in m["targets"]:
            assert t["acceptance_known"]
            k = t["start_ms"] // 60000 % 1440
            eligible.add(k)
            for j, v in enumerate(s["btc"].get(t["market"]["cid"][2:], [[0,0,0]]*5)):
                btc[k+j] = v
        for minute in range(60):
            k, bit = 60 * hour + minute, 1 << minute
            books = {cid for cid,v in p["markets"].items() if v[2] & bit}
            trades = sum(bool(v[3] & bit) for v in p["markets"].values())
            counts[k] = (len(books), trades)
            if start-1 <= k <= end+1:
                print(f"{h}:{minute:02d}", len(books), trades, "BTC", btc[k])
            if start <= k < end:
                assert trades == 0 and books
                book_counts.append(len(books))
                seen.update(books)
    assert counts[start-1][1] > 0 and len(book_counts) == end-start
    aug26 = day == "2026-08-26"
    windows = set(range(265,465,5) if aug26 else range(400,480,5))
    assert windows <= eligible
    positions = [sum(any(btc[k+j]) for k in windows) for j in range(5)]
    if aug26:
        assert counts[242] == (1270,26) and counts[476] == (380,0) and counts[477] == (2546,89)
        assert (len(book_counts), min(book_counts), max(book_counts), len(seen)) == (234,37,1462,6494)
        assert any(btc[262]) and positions == [40,40,0,37,40]
        assert [btc[k] for k in (467,472,477)] == [[0,1,0],[0,2,0],[0,15776,220]]
    else:
        assert (len(book_counts), min(book_counts), max(book_counts), len(seen)) == (88,21,2851,6142)
        assert counts[391] == (1567,25) and counts[479] == (83,0) and positions == [16,16,0,14,16]
assert sha(("\n".join(proof)+"\n").encode()) == "326d2efc3d699db71697162d0fc1583e348fa0e57a5fc9ac81ec4f4b423fb366"
PY
```
