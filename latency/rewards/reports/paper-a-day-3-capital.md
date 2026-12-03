# Бумажный счёт А за третьи сутки. Капитал и цены выхода

За 24 часа со 2 декабря 22:11 до 3 декабря 22:11 UTC модель P открыла одну бумажную покупку, модель O — одну. Модельные выплаты за позиции, перенесённые с первых суток, превысили их себестоимость на **$4,80 у P и $13,00 у O**. Для новых покупок официальный исход к границе суток отсутствовал. Из-за пропуска книг стоимость продажи открытого портфеля и полный торговый результат суток неизвестны.

| Денежный учёт за сутки | P, исполнение сквозь цену | O, исполнение при касании |
|---|---:|---:|
| Свободно у начала → конца суток | $6,20 → $10,80 | $0,00 → $7,00 |
| Занято покупками и резервом | $193,60 → $189,20 | $200,00 → $193,00 |
| Себестоимость учтённых долей | $173,60 → $169,20 | $180,00 → $160,60 |
| Резерв сверх себестоимости | $20,00 → $20,00 | $20,00 → $32,40 |
| Валовая выплата за перенесённые позиции | $20,00 | $40,00 |
| Себестоимость рассчитанных позиций | $15,20 | $27,00 |
| Новые покупки / комиссия maker | $10,80 / $0 | $7,60 / $0 |
| Полностью оценённые по встречному спросу позиции на конец суток | 0 из 14 | 0 из 15 |

Модели ведут отдельные банки по $200. По правилам модели реализованный убыток уменьшает доступный лимит, а прибыль восстанавливает его до $200. У P лимит вырос с $199,80 до $200 после расчёта Парижа, у O на обеих границах он составлял $200. На конец суток P держала 320 долей в 13 позициях с известным количеством и резерв $20 на прежнюю неопределённую позицию. У O остались 320 долей в 13 определённых позициях и две неопределённые позиции. В одной из них учтена покупка ещё 20 NO на Латника. Под эту позицию оставалось занято $20, включая известную себестоимость $7,60. Для встречной заявки на 20 YES по $0,59 максимальный расход — $11,80. [Состав резерва после разрыва](20261203-0345-first-overdue.md)

### Что принесло выплату

В 23:34:13.356 UTC 2 декабря площадка подтвердила исход NO по температуре Парижа. Каждая модель держала 20 NO по $0,76 и получила в бумажном учёте $20. Публичная сделка, на которой модель засчитала исходную покупку, имела объём 17,68 доли. При ограничении этим объёмом прибыль по позиции составила бы $4,2432. В 03:04:44.308 UTC 3 декабря пришёл официальный исход NO по температуре Гонконга. У O были 20 NO себестоимостью $11,80, выплата составила $20. У P долей в этом рынке не было. [Париж](20261202-2334-paris.md) · [Гонконг](20261203-0304-hong-kong.md)

### Новые покупки и наблюдаемые цены продажи

- **P, Буэнос-Айрес.** 2 декабря в 23:59:49 UTC модель засчитала 20 NO по своему лимиту $0,54. Основанием была публичная покупка 18,91 YES по $0,47, что соответствует $0,53 за NO и проходит сквозь лимит $0,54. Её объём ограничивает покупку, обоснованную этим принтом, до 18,91 NO с себестоимостью $10,2114. Через 5, 30 и 120 минут модель по середине стакана оценила результат в +$0,10 на каждом горизонте. В двух снимках вокруг двухчасовой отметки по прямому спросу $0,54 можно было продать 20 NO за $10,80, то есть выйти в ноль до комиссии. Это отдельные оценки одной открытой покупки. [Цена выхода через два часа](20261203-015949-buenos-aires-exit.md)
- **O, Говард Латник.** 3 декабря в 03:22:16 UTC публичная покупка 100,65 YES по $0,62 коснулась цены модельной покупки 20 NO по $0,38. В 03:24:00.001 учёт пометил встречное исполнение YES как неизвестное. В 03:27:22.320 UTC прямой стакан NO показывал спрос на 40 долей по $0,36 и предложение по $0,46. Для уже учтённых 20 NO переоценка по середине $0,41 дала **+$0,60**, а возможная продажа по видимому спросу дала **$7,20 выручки и −$0,40 до комиссии**. Этот снимок получен через 5 мин 6,320 с после покупки и использован движком при оценке в 03:28. В 03:27:29.104 второй запрос подтвердил цену и объём спроса. Тариф продажи в локальной карточке неизвестен. Книг для горизонтов 30 и 120 минут не было. [Метки переоценок](20261203-0324-0359-accounting.md)

В конце суток для обеих моделей не было ни одной пригодной прямой книги за последнюю минуту. У P 13 строк инвентаря остались без цены и одна с неизвестной позицией. У O соответственно 13 и две. Величину суточного выхода нельзя получить из более ранней внутридневной котировки.

### На сколько отборов хватило денег

В 5 из 24 почасовых отборов имелись своевременные данные, в каждом из пяти было 10 выбранных рынков. У P деньги ограничили 49 из 50 решений «рынок в часовом отборе», у O — все 50. В остальных 19 часовых отборах не было свежих книг для оценки. Внутри часа расчёт прежней позиции мог высвободить деньги между отборами. Поэтому за сутки в поминутных журналах появились 82 постановки P и 20 постановок O. Одна новая покупка пришлась на каждую модель.

### Проверка

Для каждой из 1440 минут полуоткрытого интервала сопоставлены решение и запись завершённого учёта. Исходы сверены с финальными ценами обоих токенов в сохранённых ответах площадки, модельные покупки — с конкретными строками публичной ленты. Балансы взяты из первичного реестра до и после суток. Почасовые отказы пересчитаны штатным алгоритмом на сохранённой очереди событий. SHA-256 файла исходной минуты Латника — `381502fc40519099d0cd91163658b599262c3c12e23c670471b7005484d527ab`. SHA-256 стандартного вывода команды — `9b048888fc1677db00e9a5e042ed34c67b79fddcce5640a054bf5038d9f88c28`.

<details>
<summary>Команда из корня рабочего клона на Mac</summary>

```sh
nice -n 10 latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from math import fsum, isclose

from pmlab.fees import market_rate
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.capture import ROOT, records
from latency.rewards.exit_depth import exit_books, report_exit_depth, sweep
from latency.rewards.quoter_account import campaign_day, print_receipt
from latency.rewards.quoter_probe import read_receipt
from latency.rewards.quoter_settlement import receipt_path, validate
from latency.rewards.quoter_store import unpack
from latency.rewards.selection_capital import report as capital_report

home = ROOT / "quoter"
campaign = json.loads((home / "campaign.json").read_bytes())["start_minute"]
start, end = campaign_day(campaign, 3)
assert (start, end) == (29937491, 29938931)


def positions(model):
    return {p["cid"]: p for p in model["open_inventory"]}


def account(db, tick):
    row = db.execute("SELECT audit FROM accounted WHERE minute=?", (tick,)).fetchone()
    return unpack(row[0])["summary"]


def balance(model):
    holdings = list(positions(model).values())
    cost = fsum(p["cost_usd"] for p in holdings)
    assert isclose(cost, model["inventory_cost_usd"])
    assert isclose(
        model["locked_usd"] + model["free_usd"], model["paper_capital_limit_usd"]
    )
    return dict(
        free=model["free_usd"],
        locked=model["locked_usd"],
        cost=cost,
        extra_reserve=model["locked_usd"] - cost,
        limit=model["paper_capital_limit_usd"],
        certain_shares=fsum(
            p["yes_shares"] + p["no_shares"] for p in holdings if not p["uncertain"]
        ),
        uncertain_recorded_shares=fsum(
            p["yes_shares"] + p["no_shares"] for p in holdings if p["uncertain"]
        ),
        uncertain_rows=len(model["uncertain_markets"]),
        rows=len(holdings),
        inventory_mid_pnl=model["inventory_mark_pnl_usd"],
    )


result = {}
with closing(read_only(home / "paper.sqlite")) as db:
    db.execute("BEGIN")
    rows = db.execute(
        "SELECT a.minute,a.records FROM accounted a JOIN decisions d USING(minute)"
        " WHERE a.minute>=? AND a.minute<? ORDER BY a.minute",
        (start, end),
    ).fetchall()
    assert [t for t, _ in rows] == list(range(start, end)), "day not fully accounted"
    before, after = account(db, start - 1), account(db, end - 1)
    rank = capital_report(db, start, end, campaign_start=campaign, variant="A")[
        "models"
    ]
    ledger = {m: [] for m in before}
    bought_tokens = {}
    for tick, packed in rows:
        for entry in unpack(packed):
            assert tick * 60000 <= entry["ts_ms"] < (tick + 1) * 60000
            ledger[entry["model"]].append(entry)
            if entry["kind"] == "fill":
                cid = entry["cid"]
                captured = print_receipt(ROOT, tick)
                minute, ordinal = map(int, entry["trade_id"].split("-"))
                trade = captured["rewarded_prints"][-ordinal - 1]
                decision = unpack(
                    db.execute(
                        "SELECT payload FROM decisions WHERE minute=?", (tick,)
                    ).fetchone()[0]
                )
                chosen = next(r for r in decision["rows"] if r["cid"] == cid)
                assert minute == tick and trade == [
                    entry["ts_ms"] // 1000,
                    cid,
                    chosen["tokens"][0],
                    "BUY",
                    entry["observed_print_price"],
                    entry["print_size"],
                ]
                assert entry["outcome"] == 1 and entry["merged_shares"] == 0
                bought_tokens[entry["model"], cid] = chosen["tokens"][1]
    for m, entries in ledger.items():
        prior, final = positions(before[m]), positions(after[m])
        flows = []
        changed = set()
        for e in entries:
            cid, kind = e["cid"], e["kind"]
            if kind == "settlement":
                proof = json.loads(receipt_path(home, cid).read_bytes())
                pair = validate(cid, proof["tokens"], proof["data"])
                assert [r["final_price"] for r in pair] == [0, 1]
                assert proof["observed_ms"] == e["ts_ms"] and e["yes_payout"] == 0
                old = prior.get(cid, {})
                payout, cost = old.get("no_shares", 0), old.get("cost_usd", 0)
                assert (
                    isclose(payout - cost, e["pnl_usd"], abs_tol=1e-9)
                    and cid not in final
                )
                flows.append([kind, cid, e["ts_ms"], payout, cost, e["pnl_usd"]])
                changed.add(cid)
            elif kind == "fill":
                assert cid not in prior and final[cid]["no_shares"] == e["size"]
                assert isclose(final[cid]["cost_usd"], e["size"] * e["price"])
                flows.append(
                    [
                        kind,
                        cid,
                        e["trade_id"],
                        e["ts_ms"],
                        e["price"],
                        e["size"],
                        e["maker_fee_usd"],
                        e["observed_print_price"],
                        e["print_size"],
                    ]
                )
                changed.add(cid)
            elif kind == "markout":
                flows.append(
                    [
                        kind,
                        e["horizon_min"],
                        e["pnl_usd"],
                        e["source"],
                        e.get("mark_observed_ms"),
                    ]
                )
            elif kind == "gap":
                quote = next(
                    v
                    for v in entries
                    if v["kind"] == "quote"
                    and v["cid"] == cid
                    and v["ts_ms"] == e["start_ms"]
                )
                assert quote["live"] == [True, False]
                flows.append(
                    [
                        kind,
                        cid,
                        e["ts_ms"],
                        e["reason"],
                        quote["size"],
                        quote["prices"][0],
                        quote["reserved_usd"],
                    ]
                )

        def untouched(inv):
            return {
                cid: [
                    p[k] for k in ("yes_shares", "no_shares", "cost_usd", "uncertain")
                ]
                for cid, p in inv.items()
                if cid not in changed
            }

        assert untouched(prior) == untouched(final)
        result[m] = dict(
            open=balance(before[m]),
            close=balance(after[m]),
            counts=Counter(e["kind"] for e in entries),
            unchanged_inventory_rows=len(untouched(final)),
            flows=flows,
            hourly_selection=rank[m],
        )
result["end_inputs"] = dict(
    slot=json.loads((ROOT / "slots" / f"{end - 1}.json").read_bytes())["reason"],
    raw=(ROOT / "minutes" / f"{end - 1}.jsonl.zst").is_file(),
    probe=read_receipt(home, end - 1)["status"],
)

# Recheck the direct NO book used for the five-minute Lutnick mark and the next probe.
fill = next(e for e in ledger["O"] if e["kind"] == "fill")
cid = fill["cid"]
valuation = next(
    e for e in ledger["O"] if e["kind"] == "markout" and e["horizon_min"] == 5
)
tick = valuation["mark_observed_ms"] // 60000
decision_token = bought_tokens["O", cid]
path = ROOT / "minutes" / f"{tick}.jsonl.zst"
direct, tariffs = [], []
with transfer_lock(DATA):
    closing_marks = report_exit_depth(ROOT, after, end)
    for m in after:
        mark = closing_marks[m]
        result[m]["exit"] = dict(
            statuses=Counter(p["status"] for p in mark["positions"]),
            complete=mark["fully_priced_positions"],
            gross=mark["gross_proceeds_usd"],
            net=mark["net_proceeds_usd"],
            pnl=mark["net_pnl_usd"],
        )
    result["lutnick_source_sha256"] = sha256(path.read_bytes()).hexdigest()
    with records(path) as packets:
        for packet in packets:
            if packet["type"] == "gamma":
                tariffs.extend(
                    market_rate(r) for r in packet["markets"] if r["conditionId"] == cid
                )
            if (
                packet["type"] != "books"
                or packet["received_ms"] != valuation["mark_observed_ms"]
            ):
                continue
            for b in packet["books"]:
                if b["market"] == cid and b["asset_id"] == decision_token:
                    direct.append((packet["received_ms"], b))
    books, fees = exit_books(ROOT, tick + 1, {cid})
    probe = books[cid]
    assert (
        probe["source"] == "half_minute_probe"
        and probe["no_book"]["asset_id"] == decision_token
    )
    assert len(direct) == 1 and tariffs == [None] and cid not in fees
    direct.append((probe["book_ms"], probe["no_book"]))
result["lutnick_known_no_exit"] = [
    dict(
        received_ms=when,
        best_bid=max((float(p), float(q)) for p, q in book["bids"]),
        best_ask=min((float(p), float(q)) for p, q in book["asks"]),
        sale=sweep(book, fill["size"], fees.get(cid)),
    )
    for when, book in direct
]
result["window"] = dict(
    start_minute=start, end_exclusive_minute=end, accounted_minutes=len(rows)
)
print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
PY
```

</details>
