# Восемь нерассчитанных рынков из группы разрыва 10:19 на 12:10 UTC

К 12:10 UTC 2 декабря из 188 заявок, потерявших видимость очереди в 10:19, оставались нерассчитанными **42 заявки на восьми рынках**. Только по Анастасии Сафта во всех восьми сценариях были подтверждены 26,05 купленной доли. Из-за пропуска возможный итоговый объём по Сафта составляет 26,05–50,50 доли при лимите $0,990 и 26,05–50,25 при $0,995. По остальным семи рынкам подтверждено ноль купленных долей. В исходной группе также были подтверждённые покупки по Нугрохо, которые рассчитали до этой отсечки. [Исходная группа](gap_1019.md) · [Расчёт по Нугрохо](settlements_1125.md) · [24 рассчитанных рынка к отсечке](settlements_1210.md)

Суммы в таблице относятся только к восьми оставшимся рынкам. Каждая строка — отдельный бумажный сценарий. Столбец «Недоступно» показывает, сколько денег удерживается из свободного остатка. Три следующих столбца в сумме дают эту сумму.

| Банк, $ | Лимит, $ | Модель очереди | Заявок | Недоступно, $ | Подтверждённая стоимость покупки, $ | Максимальная дополнительная стоимость покупки, $ | Остаток из-за округления, $ |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 000 | 0,990 | Консервативная | 4 | 200 | 25,78950 | 174,19050 | 0,02000 |
| 1 000 | 0,990 | С оценкой отмен | 4 | 200 | 25,78950 | 174,19050 | 0,02000 |
| 1 000 | 0,995 | Консервативная | 3 | 150 | 25,91975 | 124,07650 | 0,00375 |
| 1 000 | 0,995 | С оценкой отмен | 3 | 150 | 25,91975 | 124,07650 | 0,00375 |
| 5 000 | 0,990 | Консервативная | 8 | 400 | 25,78950 | 374,17050 | 0,04000 |
| 5 000 | 0,990 | С оценкой отмен | 8 | 400 | 25,78950 | 374,17050 | 0,04000 |
| 5 000 | 0,995 | Консервативная | 6 | 300 | 25,91975 | 274,07275 | 0,00750 |
| 5 000 | 0,995 | С оценкой отмен | 6 | 300 | 25,91975 | 274,07275 | 0,00750 |

При лимитах $0,990 и $0,995 эти рынки удерживали соответственно 20% и 15% начального банка $1 000. Для банка $5 000 доли составляли 8% и 6%. Покупку 26,05 доли по Сафта модель связала со сделкой SELL 26,05 доли по $0,977 при нулевой очереди впереди. Модель учитывает стоимость покупки по своему лимиту. Оставшийся неподтверждённый объём по этой заявке может составлять до 24,45 или 24,20 доли соответственно. Себестоимость купленных долей ещё не определяет прибыль.

При размещении движок вычитает из свободных денег $50 и округляет размер заявки вниз до сотых доли. Поэтому у каждой заявки остаются $0,00500 при лимите $0,990 или $0,00125 при $0,995, которые невозможно потратить на покупку. При потере очереди движок оставляет весь дебет $50 до расчёта. В этот момент он снимает $50 с зарезервированного капитала и возвращает сумму, зависящую от исхода и границ исполнения. Остаток от округления входит в минимальный возврат средств даже при проигрыше и максимальном возможном исполнении. Сумма выплат на 12:10 для этих восьми рынков неизвестна. [Размещение, обработка пропуска и расчёт в движке](engine.py)

Проверка читает журнал событий бумажной модели в SQLite до 12:10:00 UTC, исключая саму отсечку. В выводе на сценарий указаны количество заявок, весь недоступный дебет, подтверждённая себестоимость, верхняя граница дополнительной стоимости и остаток от округления. Два запуска дали одинаковый вывод с SHA-256 `a9540e9e11403a4f7cd664dba30b7570506b2f2944d87b85ff8d1b414bed88f6`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter, defaultdict
from decimal import Decimal as D
import json
import sqlite3
from latency.postgame.gap_1019 import BUDGET, GAP, GAP_SEGMENT, ROOT

end = 1796213400000000000
safta = "0xa001b108cc1a0fec0af0878d78dd0b446d5645da18a4617882cb5f4a1197fbc4"
db = sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
db.execute("BEGIN")
assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= end
group = list(db.execute(
    "SELECT cid,cell,body FROM audit WHERE at_ns=? AND segment=? AND kind='censored' ORDER BY cid,cell",
    (GAP, GAP_SEGMENT)))
assert (len(group), len({cid for cid, _, _ in group})) == (188, 32)
cells, markets = defaultdict(Counter), set()
for cid, cell, censored in group:
    events = [(kind, ns, json.loads(body)) for kind, ns, body in db.execute(
        "SELECT kind,at_ns,body FROM audit WHERE cid=? AND cell=? AND at_ns<? ORDER BY at_ns,seq",
        (cid, cell, end))]
    tail = [kind for kind, ns, _ in events if ns >= GAP]
    if tail == ["censored", "settled"]:
        continue
    assert tail == ["censored"]
    (placed,) = [b for k, t, b in events if k == "placed" and t < GAP]
    assert not any(k == "order_end" for k, _, _ in events)
    markets.add(cid)
    price, size = D(placed["price"]), D(placed["shares"])
    known = D(json.loads(censored)["known_filled"])
    fills = [b for k, t, b in events if k == "eligible_print" and t < GAP and D(b["fill"])]
    assert sum(D(b["fill"]) for b in fills) == known == (D("26.05") if cid == safta else 0)
    if cid == safta:
        (fill,) = fills
        assert (fill["side"], fill["level"], D(fill["volume"]), D(fill["ahead_before"])) == (
            "SELL", 9770, D("26.05"), 0)
    row = cells[cell]
    row.update(count=1, held=BUDGET, known=known*price,
               extra=(size-known)*price, rounding=BUDGET-size*price)
assert len(markets) == 8 and len(cells) == 8 and sum(x["count"] for x in cells.values()) == 42
for cell, r in sorted(cells.items()):
    assert r["held"] == r["known"] + r["extra"] + r["rounding"]
    print(cell, r["count"], r["held"], r["known"], r["extra"], r["rounding"])
PY
```
