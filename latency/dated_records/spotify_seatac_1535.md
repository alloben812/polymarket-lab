# Книги Spotify и конец предложения SeaTac, 1 декабря 2026

К последнему запечатанному кадру в 15:35:00.037695 UTC все 141 книги Spotify, которые удалось увидеть после макропаузы, были валидны. У девяти дополнительных рынков обнаружено 15 временных расхождений глубины с лучшими уровнями, от 3 мкс до 8,267 мс. Последним восстановился стакан рынка о третьем месте Bad Bunny в 15:30:21.903021. Соединение у всех пяти сегментов общее. Если дальше запись будет непрерывной, у всех 131 наблюдавшихся дополнительных рынков 48 часов могут накопиться 3 декабря в 15:30:21.903021. У всех десяти наблюдавшихся основных рынков остаётся срок 15:11:11.555324 того же дня. У остальных 431 из 572 зарегистрированных рынков прямой снимок в этой сессии отсутствует.

В Сиэтле у корзины 5,75–6,75″ прямое предложение YES по $0,001 объёмом 23 036,08 доли продержалось на двух полных минутных проверках, в 15:11 и 15:12. В 15:12:02.008814 глубина стала неопределённой, через 24,336 мс в 15:12:02.033150 пришёл валидный стакан с пустой стороной продажи. Она оставалась пустой до среза. Локальный поток и полные публичные минуты с 15:10 по 15:34 включительно дали ноль сделок в этой корзине. Причину исчезновения заявок эти данные не устанавливают. Оба такта относятся к одному предложению. Новых бумажных покупок при исчерпанном бюджете $50 не было. [Первоначальный уровень и стоимость](protected_gap_1510.md)

## Повтор из корня клона

Команда сводит исходные файлы к одной контрольной сумме из имён и SHA-256. Контрольная сумма каталога, файла с идентификаторами корзины, пяти сегментов и 25 минут публичной ленты — `0973099e96f659626e2e69ecb47a6e704fdcf1c8b22811b40c7cfb090666f7c0`. Даты и длительности относятся к часам приёма на Mac.

```sh
latency/.venv/bin/python - <<'PY'
import gzip, json
from hashlib import sha256
import zstandard
from latency.dated_records.protected_gap_1510 import AFTER, CATALOG, CLM, HOME, ROOT, S, audit_session, digest, stamp, summarize
from latency.dated_records.recorder import Depth, entries
from latency.dated_records.annual_signals import universe
from latency.rewards.trades import slot_path

files = sorted(p for p in (HOME / "segments").glob("*.jsonl.zst")
               if AFTER <= p.name.split(".")[0] <= "01796139000054326000")
roster = {m["condition_id"]: m for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
          if m["family"] == "spotify_wrapped"}
books = audit_session([p.name.split(".")[0] for p in files], roster)
assert books.confirmed == 1796139300037695000 and not books.open_losses
for role, group in summarize(books, roster).items():
    affected = [cid for cid in books.losses if roster[cid]["role"] == role]
    print(role, group["valid"], len(affected), group["all_48h"])
widths = [b - a for intervals in books.losses.values() for a, b in intervals]
last = max(books.known_since, key=books.known_since.get)
print("losses", len(widths), min(widths), max(widths), "ns", roster[last]["question"])

leg = json.loads(CLM.read_bytes())["sources"]["SEA"]
depth, transitions, prints = Depth(), [], 0
for path in files:
    for kind, t, _, msg in entries(path):
        if kind == "header":
            u = universe(HOME, msg)
            yes, no = [u.tokens[leg[s + "_token"]]["i"] for s in ("yes", "no")]
            market = u.markets[u.market_index[yes]]
            assert market["condition_id"] == leg["condition_id"]
            assert market["tokens"][market["canonical"]] == leg["yes_token"]
        if kind != "frame":
            continue
        prints += sum(row[0] == "t" and row[1] in (yes, no) for row in msg)
        updates = [row for row in msg if row[1] == yes and row[0] in ("d", "s")]
        for row in updates:
            depth.apply(row, t)
        if updates:
            book = depth.levels()
            best = None if book is None else book["asks"][:1]
            if not transitions or best != transitions[-1][1]:
                transitions.append((t, best))
print("last transitions", [(stamp(t), best) for t, best in transitions[-3:]])
pub, total = [], 0
for minute in range(1796137800 // 60, 1796139300 // 60):
    path = slot_path(ROOT.parent / "rewards", minute)
    row = json.loads(zstandard.ZstdDecompressor().decompress(path.read_bytes()))
    assert row["minute"] == minute and row["complete"]
    assert row["bracket_older_s"] < minute * 60 and row["bracket_latest_s"] >= (minute + 1) * 60
    pub.append(path)
    total += row["counts"].get(leg["condition_id"], 0)
print("WS prints / public minutes / public prints", prints, len(pub), total)
manifest = "".join(f"{p.name} {digest(p)}\n" for p in [CATALOG, CLM, *files, *pub])
print("manifest SHA-256", sha256(manifest.encode()).hexdigest())
PY
```
