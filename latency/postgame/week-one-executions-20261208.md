# Исполнения восьми спортивных моделей за первую календарную неделю

С 1 декабря 03:14:01.531592 до 8 декабря 03:14:01.531592 UTC модельные заявки зарегистрированы на 1 125 разных рынках. На 72 рынках публичные сделки подтвердили покупку хотя бы одной моделью после учёта очереди и официального времени закрытия. Для 671 рынка движок отметил неопределённость объёма хотя бы одной заявки. Рынки в этих группах могут совпадать.

Из 168 часов подтверждено 47,397937 ч рыночной связи. Последний подтверждённый сетевой кадр пришёл 3 декабря в 03:27:49.941565 UTC. Заявки, исполнения и доходность за всю неделю остаются неизвестными. [Последняя сверка исходного кадра](sixth-day-20261207.md)

### Покупки и расчёты

Каждая строка — отдельный счёт. Число положительных исполнений в ленте учитывает каждую запись с числовым `eligible_print.fill > 0`. Колонка «Куплено» считает по одному сочетанию рынка и модели с положительным количеством подтверждённых долей. Один ордер может получить несколько частичных исполнений. В колонке «Рассчитано» только покупки с действительным исходом и отметкой `settled`. «Неясный объём» — число заявок с неопределённым исполнением по флагу движка.

| Банк, $ | Цена, $ | Очередь | Заявки | Положительные исполнения | Куплено | Рассчитано | Убыточных | Неясный объём | Учтённый итог, $ | Учтённый итог / 7, $ |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 000 | 0,990 | Только сделки | 395 | 10 | 10 | 10 | 0 | 214 | 4,14280 | 0,591829 |
| 1 000 | 0,990 | С оценкой отмен | 395 | 24 | 18 | 16 | 0 | 213 | 7,31420 | 1,044886 |
| 1 000 | 0,995 | Только сделки | 396 | 31 | 25 | 24 | 0 | 215 | 5,21375 | 0,744821 |
| 1 000 | 0,995 | С оценкой отмен | 396 | 31 | 25 | 24 | 0 | 215 | 5,21375 | 0,744821 |
| 5 000 | 0,990 | Только сделки | 1116 | 22 | 22 | 21 | 0 | 667 | 7,66540 | 1,095057 |
| 5 000 | 0,990 | С оценкой отмен | 1116 | 42 | 36 | 32 | 0 | 662 | 13,31680 | 1,902400 |
| 5 000 | 0,995 | Только сделки | 1060 | 65 | 55 | 52 | 1 | 621 | -38,82020 | -5,545743 |
| 5 000 | 0,995 | С оценкой отмен | 1060 | 68 | 57 | 54 | 1 | 620 | -38,31770 | -5,473957 |

Итог учитывает цену покупки и выплату только по известным долям с подтверждённым исходом. Комиссия пассивной покупки по правилам модели равна нулю. Последняя квитанция содержит 312 463 сообщения со стаканами, 149 836 сообщений о сделках и 27 глобальных маркеров разрыва (25 отдельных эпизодов). Последний столбец делит эту сумму на семь календарных суток. Пропуски могли скрыть как прибыльные, так и убыточные покупки. [Правила исполнения](README.md)

### Очередь, время ожидания и капитал

Для очереди и задержек указаны медиана и 90-й процентиль. Очередь выражена в долях перед заявкой и рассчитана по всем постановкам. Время до первого исполнения взято по колонке «Куплено». Обе задержки до закрытия/проводки взяты по колонке «Рассчитано», отсчёт ведётся от постановки. Денежные остатки относятся к последнему принятому сегменту.

| Банк, $ | Цена, $ | Очередь | Впереди, доли | До первого исполнения, с | До официального закрытия, с | До проводки по купленным долям, с | Свободно по нижней оценке, $ | Зарезервировано, $ | Макс. резерв, $ |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 000 | 0,990 | Только сделки | 2 714 / 16 907,5 | 469,437 / 686,987 | 8 290,057 / 13 927,022 | 8 440,901 / 14 452,963 | 454,14280 | 550,00000 | 1000,000 |
| 1 000 | 0,990 | С оценкой отмен | 2 714 / 17 081,9 | 253,766 / 614,054 | 7 751,679 / 13 927,022 | 8 153,605 / 14 452,963 | 416,31340 | 591,00080 | 1000,00000 |
| 1 000 | 0,995 | Только сделки | 0 / 406 | 340,649 / 4 302,696 | 8 290,057 / 14 857,048 | 8 440,901 / 14 962,816 | 255,21500 | 749,99875 | 1000,00000 |
| 1 000 | 0,995 | С оценкой отмен | 0 / 406 | 340,649 / 4 302,696 | 8 290,057 / 14 857,048 | 8 440,901 / 14 962,816 | 255,21500 | 749,99875 | 1000,00000 |
| 5 000 | 0,990 | Только сделки | 2 721 / 19 703,28 | 277,122 / 1 133,543 | 8 215,326 / 9 170,14 | 8 417,928 / 9 338,801 | 2607,67040 | 2399,99500 | 5000,00000 |
| 5 000 | 0,990 | С оценкой отмен | 2 721 / 19 703,28 | 210,283 / 904,229 | 7 779,343 / 9 170,14 | 8 178,916 / 9 338,801 | 2572,32100 | 2440,99580 | 5000,00000 |
| 5 000 | 0,995 | Только сделки | 0 / 400 | 194,466 / 1 593,214 | 7 993,419 / 14 303,743 | 8 378,979 / 14 694,241 | 2861,18230 | 2099,99750 | 4999,99500 |
| 5 000 | 0,995 | С оценкой отмен | 0 / 400 | 204,545 / 1 593,214 | 7 903,226 / 14 303,743 | 8 324,452 / 14 694,241 | 2861,68480 | 2099,99750 | 4999,99500 |

### Выписки по убыточным покупкам

Один рынок дал две подтверждённые убыточные покупки. Два сценария с банком $5 000 и лимитом 0,995 получили по 50,25 доли NO на победу «Челси». Публичная сделка пришла 2 декабря в 21:20:49.593096 UTC. Gamma рассчитала рынок в YES, в 21:49:13.802331 UTC у каждой модели учтён результат −$49,99875. Книга при постановке, принт и официальный исход привязаны к шести строкам исходных сегментов. [События и цены](first_confirmed_loss_2149.md) · [Сегменты и номера строк](first_confirmed_loss_2149.py) · [Хронология спортивного табло](chelsea_score_at_entry.md)

В пределах квитанции обнаружено 0 конфликтов между источниками исхода. В каждой из восьми моделей число заявок, которые могли зависеть от отозванной выплаты, равно нулю. Во всех восьми ячейках флаг точного денежного результата отключён из-за неопределённости исполнения.

### Независимая проверка

Курсор SQLite и опубликованный снимок счетов совпали по последнему из 5 718 сегментов, `01796268450033904000.jsonl.zst`. Внутренний SHA-256 движка `e691d6f046909c1e8d7820c44c2750fd013025b87070cb967f414310dbacd16d`. Распределения и проводки восстановлены из записей аудита по нарастающему номеру. Остатки восьми счетов сверены с сохранённым состоянием `meta.accounts` в той же транзакции. Проверка использует SQLite под общим замком. При повторном запуске из текста отчёта SHA-256 однострочного JSON со всеми восемью счетами и последним переводом строки составил `3ebace1b7c5c371e7918bc9677d45e4cf36c87c5d2f66f751eeedb7df34b0ddd`.

Запуск из корня рабочей ветки на Mac приведён ниже. При продвижении курсора команда по-прежнему воспроизводит исполнения и распределения по зафиксированному сегменту. Сверка изменяемого снимка и денежных остатков выполняется, пока оба курсора соответствуют указанной квитанции.

<details><summary>Команда сверки</summary>

```sh
PYTHONDONTWRITEBYTECODE=1 latency/.venv/bin/python - <<'PY'
import json, sqlite3, statistics, time
from decimal import Decimal as D
from pathlib import Path
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import CELLS
from latency.postgame.first_day_audit import FIRST

root = Path("latency/data/postgame")
seal = "01796268450033904000.jsonl.zst"
end = FIRST + 7 * 86400 * 10**9
assert time.time_ns() >= end
orders, disputes = {}, set()
cols = ("orders", "filled_orders", "settled_filled", "losses", "uncertain",
        "queue_ahead_shares", "first_fill_seconds", "official_close_minus_placement_seconds",
        "observed_capital_release_minus_placement_seconds", "settled_net_usd")
def quant(values):
    values = sorted(map(float, values))
    return {"n":len(values), "median":statistics.median(values) if values else None,
            "p90":values[(9*len(values)+9)//10-1] if values else None}
with transfer_lock(root.parent), sqlite3.connect(
        (root/"paper.sqlite").resolve().as_uri()+"?mode=ro", uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    seal_sha, through, coverage = db.execute(
        "SELECT s.sha,s.through,m.state FROM segments s JOIN capture_meter m ON m.name=s.id WHERE s.id=?",
        (seal,)).fetchone()
    assert json.loads(coverage)["first_book_ns"] == FIRST and through < end
    rows = db.execute("""SELECT cell,cid,at_ns,kind,body FROM audit
        WHERE segment<=? AND at_ns>=? AND at_ns<? AND (cell IS NOT NULL OR kind='outcome_conflict')
        ORDER BY seq""", (seal, FIRST, end))
    for cell, cid, at, kind, raw in rows:
        if kind == "outcome_conflict":
            disputes.add(cid)
            continue
        if kind == "not_placed":
            continue
        body = json.loads(raw)
        key = cell,cid
        if kind == "placed":
            assert key not in orders and cell in CELLS
            orders[key] = dict(at=at,price=D(body["price"]),side=body["side"],
                ahead=D(body["ahead"]),fills=[],count=0,unknown=False,pay=None)
            continue
        o = orders[key]
        if kind == "eligible_print" and D(body["fill"]) > 0:
            o["fills"].append((at,D(body["fill"])))
            o["count"] += 1
        elif kind in ("censored","incomplete_trade","ambiguous_same_token_trade"):
            o["unknown"] = True
        elif kind == "late_official_close":
            cut = body["closed_ns"]
            paid = [row for row in o["fills"] if o["at"] < cut and row[0] <= cut]
            assert sum(q for _,q in o["fills"])-sum(q for _,q in paid) == D(body["excluded_shares"])
            o["fills"] = paid
        elif kind == "settled":
            qty = sum((q for _,q in o["fills"]),D(0))
            net = qty * (int(o["side"] == body["winner"]) - o["price"])
            assert o["pay"] is None and qty == D(body["known_shares"]) and net == D(body["known_pnl"])
            assert body["closed_ms"] is not None and body["uncertain"] == o["unknown"]
            o["pay"] = at, body["closed_ms"]*10**6, net
        elif kind == "payout_revoked":
            assert o["pay"] and o["pay"][2] == D(body["former_net"])
            o["pay"] = None
    fact = json.loads((root/"paper-status.json").read_bytes())
    checked = (fact["last_segment"] == db.execute("SELECT max(id) FROM segments").fetchone()[0] == seal)
    out = {"seal":seal,"engine_sha":seal_sha,"through_ns":through,"end_ns":end,
           "capture":json.loads(coverage),"conflicts":sorted(disputes),"cells":{},"losses":[]}
    if checked:
        assert fact["through_ns"] == through
        accounts=json.loads(db.execute("SELECT v FROM meta WHERE k='accounts'").fetchone()[0])
    for cell in sorted(CELLS):
        group = [(cid,o) for (c,cid),o in orders.items() if c==cell]
        bought = [(cid,o) for cid,o in group if o["fills"]]
        paid = [(cid,o) for cid,o in bought if o["pay"] and cid not in disputes]
        loss = [(cid,o) for cid,o in paid if o["pay"][2]<0]
        net=sum((o["pay"][2] for _,o in paid),D(0))
        x=dict(orders=len(group),filled_orders=len(bought),settled_filled=len(paid),
            losses=len(loss),uncertain=sum(o["unknown"] for _,o in group),
            positive_prints=sum(o["count"] for _,o in group), settled_net_usd=str(net),
            known_net_over_7=str((net/7).quantize(D(".000001"))),
            queue_ahead_shares=quant(o["ahead"] for _,o in group),
            first_fill_seconds=quant((o["fills"][0][0]-o["at"])/1e9 for _,o in bought),
            official_close_minus_placement_seconds=quant((o["pay"][1]-o["at"])/1e9 for _,o in paid),
            observed_capital_release_minus_placement_seconds=quant((o["pay"][0]-o["at"])/1e9 for _,o in paid))
        if checked:
            snap=fact["cells"][cell]
            for k in cols:
                if k=="settled_net_usd": assert D(snap[k])==net
                else: assert x[k]==snap[k], (cell,k,x[k],snap[k])
            for k,dbkey in (("free_cash_floor_usd","cash"),("committed_usd","committed"),("peak_committed_usd","peak")):
                amt=D(accounts[cell][dbkey])
                if dbkey=="cash": amt=max(D(0),amt)
                assert D(snap[k])==amt
                x[k]=str(amt)
            for k in ("capital_sequence_uncertain","settled_amounts_exact","possibly_capital_dependent_orders",
                      "reversed_payout_ns","outcome_conflicts","open_orders"):
                x[k]=snap[k]
        for cid,o in loss:
            out["losses"].append([cell,cid,str(o["pay"][2])])
        out["cells"][cell]=x
    out["unique_markets_with_purchase"]=len({cid for (_,cid),o in orders.items() if o["fills"]})
    out["unique_markets_with_placement"]=len({cid for _,cid in orders})
    out["unique_markets_with_execution_uncertainty"]=len({cid for (_,cid),o in orders.items() if o["unknown"]})
    out["snapshot_matches_checkpoint"]=checked
print(json.dumps(out,sort_keys=True,ensure_ascii=False))
PY
```

</details>
