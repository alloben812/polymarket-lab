# Порог 48,5 ГБ остановил сбор цен и публичных сделок C13

3 декабря 2026 года в 03:26:12.721462 UTC в `latency/data` было выделено 48 484 175 872 байта, на 15 824 128 ниже порога. К 03:27:47.367599 было выделено **48 504 684 544** байта, на 4 684 544 выше. На том же томе оставалось 665 960 206 336 свободных байтов. Защиту вызвал лимит исследовательских данных. Время пересечения известно с точностью до интервала между двумя замерами. [Настройки порога](../../disk_policy.py)

| Время UTC | Проверенный результат для C13 |
|---|---|
| 03:26:00.851 | Запечатана публичная лента за 03:23. Все наблюдаемые рынки сверены, данные есть в А, Б и В. До срабатывания защиты лента за 03:24 ожидала появления более новой сделки в Data API, необходимой для проверки верхней границы минуты. |
| 03:27:29.104 | Последняя адресная проба получила 15 из 16 запрошенных пар. |
| 03:27:59.466 | Завершён общий обход слота 03:27. Оба списка наград полны, сохранены цены обеих сторон 8 900 рынков. |
| 03:28:00.301 | Для следующего общего обхода записана квитанция `disk_guard`, файла цен за 03:28 нет. |
| 03:28:00.354 | Сборщик публичных сделок записал `disk_guard`. Первая ещё не запечатанная минута ленты — 03:24. |
| 03:28:24.202 | Для 16 запрошенных рынков адресная проба записала `disk_guard` до отправки запроса. |
| Решения 03:28 и 03:29 | Все 17 уникальных рынков имели цены из снимков 03:26 и 03:27 соответственно. |
| Решение 03:30 | Первая полностью пустая оценка во всех трёх корзинах: у А 0/10, у Б 0/10, у В 0/7, после устранения совпадений 0/17. Во всех трёх реестрах причина `missing_recent_book`. Корзины сохранены. В 03:30:24.110 адресная проба записала `empty_roster`: запросить цены по списку пригодных кандидатов было невозможно. |

**Позиция при остановке.** В 03:22:16 в публичной ленте прошла покупка 100,65 YES по $0,62 на рынке выступления Говарда Латника перед Конгрессом до 17 декабря. А/O смоделировал покупку 20 NO по $0,38 на касании, стоимость $7,60, комиссия maker $0. Объём публичной сделки превышал размер заявки. В 03:23 модель оставила только встречную заявку YES по $0,54 на 20 долей с резервом $20. На конец подтверждённого учёта в А/O оставалось $7 свободных, в А/P — $10,80. За последующие минуты без публичной ленты нельзя установить, состоялась ли встречная покупка. Три плановые переоценки новой позиции назначены на 03:28, 03:53 и 05:23 UTC. [Как расчёт Гонконга высвободил первый резерв на Латника](20261203-0304-hong-kong.md)

При проверке к 03:27 три процесса вернули `recording`, `quoter verify` воспроизвёл 3 193, 3 084 и 3 084 учтённые минуты. Запись минутных решений продолжилась и после отказа входных источников. Учёт сделок имеет срок ожидания 20 минут после конца соответствующей минуты. Для 03:24 это 03:45 UTC. Панель на 03:25:57 публиковала кандидатов по снимку 03:24 и прежние 96 строк за полные часы до 03:00 UTC. [Правила ожидания ленты](../quoter_account.py)

### Регистратор 4.4 продолжал писать уже открытый сегмент

Сегмент 03:21:46.640–03:31:47.692 UTC охватил 185 рынков. Даже после замера в 03:27:47.367599 в нём сохранилось **388 718 рыночных сообщений**, включая **685 строк сделок**, без маркера разрыва. Для консервативной границы пересчёт начинается с 03:27:47.368. Последняя сделка пришла в 03:31:46.570, последнее рыночное сообщение — в 03:31:46.649. За весь сегмент сохранены 3 593 полных обновления стакана и 1 615 сообщений о сделках. В спортивной ленте была только метка начала сегмента. Новых событий после [счёта «Сан-Хосе» — «Хьюстон»](../../sources/reports/2026-12-03-0319Z-san-jose-houston.md) не зарегистрировано.

**В 03:31:47.873**, через 181 мс после закрытия сегмента без ошибок, служба записала `disk_guard` перед созданием следующего. На этой границе наблюдение за новыми событиями 4.4 прервалось. Время события, пришедшего после последней записи, по этому источнику неизвестно. [Проверка перед каждым новым сегментом](../../sources/watcher.py)

### Проверка

Два коротких состояния служб перезаписываются при следующем опросе. Ниже сохранены полученные в этом срезе поля и SHA-256 записи. Остальные цифры воспроизводит команда по постоянным квитанциям, SQLite и сжатой рыночной ленте.

| Источник | Сохранённые поля | SHA-256 |
|---|---|---|
| C13, повторный отказ по сделкам в 03:29 | `{"state":"disk_guard","at":1796268540.3926668}` | `4d4657a9d24f7338b1e3b067f92766a86f57966f1490955f9b594ee73b29be6c` |
| 4.4, первая остановка после сегмента | `{"state":"disk_guard","at":1796268707873}` | `d15aabd4be587d94c11da29aec9bcfa22f9203c40e27fd64990960c6dd094b51` |

<details>
<summary>Воспроизведение из корня клона</summary>

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from datetime import datetime, UTC
from hashlib import sha256
import gzip
import json
import re
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_account import print_receipt, GRACE
from latency.rewards.quoter_probe import read_receipt
from latency.rewards.quoter_receipt import HOME, account_home, unpack

base = 29937780


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


with transfer_lock(DATA):
    with closing(read_only(DATA / "disk-observations.sqlite")) as db:
        print(
            "allocated/free",
            db.execute(
                "SELECT ns,allocated,free FROM observations "
                "WHERE ns BETWEEN ? AND ? ORDER BY ns",
                (1796268372721462000, 1796268467367599000),
            ).fetchall(),
        )
    for offset in (27, 28, 29, 30):
        tick = base + offset
        slot_path = HOME.parent / "slots" / f"{tick}.json"
        slot = json.loads(slot_path.read_bytes())
        sample = read_receipt(HOME, tick)
        print(
            "books",
            offset,
            slot.get("finished_ms"),
            slot.get("both_books"),
            slot.get("reason"),
            sample["status"],
            sample["requested_markets"],
            sample["valid_pairs"],
            sample["finished_ms"],
        )
    for name in "ABV":
        with closing(read_only(account_home(HOME, name) / "paper.sqlite")) as db:
            result = []
            for t, raw, reason in db.execute(
                "SELECT minute,payload,reason FROM decisions WHERE minute BETWEEN ? AND ? ORDER BY minute",
                (base + 28, base + 30),
            ):
                decision = unpack(raw)
                result.append(
                    (
                        t - base,
                        reason,
                        decision["source_minute"],
                        len(decision["roster"]),
                        sum(r["mid"] is not None for r in decision["rows"]),
                    )
                )
            print("decisions", name, result)
    with closing(read_only(HOME / "paper.sqlite")) as db:
        for t, raw, info in db.execute(
            "SELECT minute,records,audit FROM accounted WHERE minute BETWEEN ? AND ? "
            "ORDER BY minute",
            (base + 22, base + 23),
        ):
            events, audit = unpack(raw), unpack(info)
            if t == base + 22:
                (fill,) = [e for e in events if e["kind"] == "fill"]
                (trade,) = [
                    i for i in audit["inputs"] if i.get("trade_id") == fill["trade_id"]
                ]
                tape = print_receipt(HOME.parent, t)
                tape_index = int(fill["trade_id"].split("-")[1])
                public = list(reversed(tape["rewarded_prints"]))[tape_index]
                assert (public[0] * 1000, public[1], public[3:]) == (
                    trade["ts_ms"],
                    fill["cid"],
                    ["BUY", 0.62, 100.65],
                )
                print(
                    "Lutnick purchase",
                    fill["model"],
                    fill["trade_id"],
                    utc(fill["ts_ms"]),
                    fill["outcome"],
                    fill["size"],
                    fill["price"],
                    fill["maker_fee_usd"],
                )
            if t == base + 23:
                (quote,) = [e for e in events if e["kind"] == "quote"]
                tape = print_receipt(HOME.parent, t)
                (position,) = [
                    x
                    for x in audit["summary"]["O"]["open_inventory"]
                    if x["cid"] == quote["cid"]
                ]
                print(
                    "last coverage",
                    utc(tape["sealed_at_ms"]),
                    tape["complete"],
                    audit["unmatched_markets"],
                    quote["prices"],
                    quote["live"],
                    quote["reserved_usd"],
                    position["no_shares"],
                    position["cost_usd"],
                    audit["summary"]["O"]["pending_markouts"],
                    "grace minutes",
                    GRACE // 60_000,
                )
    segment = "1796268106640"
    folder = DATA / "sources"
    receipt = json.loads((folder / "reduced" / f"{segment}.json").read_bytes())
    print(
        "C5 sealed",
        utc(receipt["start"]),
        utc(receipt["end"]),
        receipt["markets"],
        receipt["counts"],
        receipt["first_reaction_counts"],
        receipt["errors"],
    )
    for name in ("book.jsonl.gz", "sports.jsonl.gz"):
        digest = sha256((folder / segment / name).read_bytes()).hexdigest()
        assert digest == receipt["files"][name]
        print("C5 digest", name, digest)
    head = re.compile(rb'^\{"t":"([^"]+)","feed":"book","ms":(\d+)')
    after_guard = Counter()
    last_frame = last_trade = None
    with gzip.open(folder / segment / "book.jsonl.gz", "rb") as stream:
        for line in stream:
            kind, ms = head.match(line).groups()
            ts = int(ms)
            if kind == b"market":
                last_frame = ts
                if b'"event_type":"last_trade_price"' in line:
                    last_trade = ts
                    after_guard["trades"] += ts >= 1796268467368
                after_guard["market_frames"] += ts >= 1796268467368
            elif kind == b"gap":
                after_guard["gap_markers"] += ts >= 1796268467368
    print(
        "remaining live capture",
        sorted(after_guard.items()),
        utc(last_frame),
        utc(last_trade),
    )
PY
```

SHA-256 результата двух прогонов — `36a0f83470c37ae213b2a6e1607249fcc873cc398e5dcc8c1af3ba2fc0ca1ecd`.

</details>
