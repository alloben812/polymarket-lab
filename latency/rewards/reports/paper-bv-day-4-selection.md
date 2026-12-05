# Четвёртые сутки Б и В · 4 декабря UTC

**Ни одна из двух стратегий не смогла выбрать рынки по свежим ценам.** Интервал с 00:00 4 декабря до 00:00 5 декабря охватывает 1 440 минут и 24 часовых отбора каждой стратегии. У Б и В зарегистрированы все 1 440 решений и все 1 440 минут учёта. Во всех решениях рабочие корзины пусты, причина — `missing_recent_book`. Во всех 24 часах каждой стратегии состав возможных кандидатов неизвестен. Измеренных отборов, где список стал пустым после применения фильтра, — 0.

В каждом из четырёх портфелей учтено 0 постановок, покупок и новых денежных проводок. Подтверждённых отказов из-за нехватки капитала тоже 0. Сколько отказов было бы при наличии цен, неизвестно.

| Портфель с лимитом $200 | Свободно | Связано | Себестоимость долей | Рынков с долями | Доли YES / NO | Рынков с неопределённым остатком |
|---|---:|---:|---:|---:|---:|---:|
| Б/P | $13,46 | $186,54 | $146,14 | 14 | 160 / 150 | 2 |
| Б/O | $14,06 | $185,94 | $160,54 | 16 | 180 / 170 | 2 |
| В/P | $6,09 | $193,91 | $7,51 | 3 | 70 / 50 | 5 |
| В/O | $15,29 | $184,71 | $68,31 | 4 | 20 / 120 | 3 |

Все четыре остатка перенесены с предыдущей полуночи и подтверждены в каждой минуте. В цифры YES/NO включены доли, успевшие попасть в учёт до прежних потерь ленты. Среди рынков с неопределённым остатком у Б/P записаны 20 NO на голосование о доверии в Кнессете и 50 NO на продолжение перемирия США и Ирана. У Б/O записаны те же 20 NO на голосование. У В/P и В/O — по 50 NO на уход Нетаньяху до 30 июня 2027 года. В остальных неопределённых позициях подтверждённых долей нет. Дополнительные исполнения и выручка от закрытия позиций неизвестны. [Предыдущая сверка капитала](paper-bv-day-3-capital.md)

**Фиксированный список 855 рынков.** За 24 полных часа в каждом режиме пропущены все **1 231 200 рынко-минут**. Сверены 48 отдельных почасовых строк и 1 440 первичных минутных квитанций. В 1 420 минутах сработал лимит диска, что соответствует 1 214 100 рынко-минутам. Ещё 20 минут, 13:20–13:40 UTC, выделены под макроэкономическую публикацию — 17 100 рынко-минут. У обоих режимов одни и те же пропуски. Для конкуренции и обеих цен котировки число наблюдений и вес равны нулю. Сами доли и возможная награда неизвестны.

<details>
<summary>Воспроизведение на Mac и контрольная сумма</summary>

Команда из корня клона читает только указанные сутки и их начальный остаток. SHA-256 стандартного вывода — `c77b697accca4b514d26b3d4d091495ef4cb75fb011cc51d3584b214c6015814`.

```sh
PYTHONDONTWRITEBYTECODE=1 latency/.venv/bin/python - <<'PY'
import csv
import json
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.quoter import HOME
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import account_home
from latency.rewards.reports.paper_bv_day3_capital import decisions

start, end = 29939040, 29940480
hours = range(start, end, 60)
root = HOME.parent
with transfer_lock(DATA):
    for name in ("B", "V"):
        with closing(read_only(account_home(HOME, name) / "paper.sqlite")) as db:
            db.execute("BEGIN")
            groups = {"B+V": defaultdict(set), "A+B+V": defaultdict(set)}
            r = decisions(db, name, start, end, {}, groups)
            assert r["minutes"] == 1440 and r["coverage"]["missing_recent_book"] == 1440
            assert r["selected_markets"] == 0 and not r["ledger_events"]
            assert [(h["utc_hour"], h["status"], h["markets"]) for h in r["hours"]] == [
                (h, "missing_recent_book", []) for h in range(24)]
            print(name, r["minutes"], r["selected_markets"], r["decision_sha256"])
            raw, = db.execute("SELECT audit FROM accounted WHERE minute=?", (end - 1,)).fetchone()
            for model, a in unpack(raw)["summary"].items():
                c = r["selection"][model]
                assert c["unmeasurable_hours"] == 24 and c["empty_after_filters_hours"] == 0
                assert a["paper_capital_limit_usd"] == 200 and a["inventory_mark_pnl_usd"] is None
                held = a["open_inventory"]
                uncertain = [(p["cid"], p["yes_shares"], p["no_shares"]) for p in held if p["uncertain"]]
                balances = [round(a[k], 2) for k in ("free_usd", "locked_usd", "inventory_cost_usd")]
                quantities = [sum(p[k] for p in held) for k in ("yes_shares", "no_shares")]
                print(name, model, "cash hours/market skips", c["hours_with_cash_skips"],
                      c["market_selections_skipped_for_cash"], "free/held/cost", balances,
                      "held markets", sum(p["yes_shares"] + p["no_shares"] > 0 for p in held),
                      "YES/NO", quantities, "uncertain", sorted(uncertain))

pool = root / "hourly_pool_share"
cohort = json.loads((pool / "cohort.json").read_bytes())
ids = cohort["markets"]
assert len(ids) == cohort["cohort_count"] == 855
assert sha256(("\n".join(sorted(ids)) + "\n").encode()).hexdigest() == cohort["ids_sha256"]
slot_reasons, macro = Counter(), []
for tick in range(start, end):
    slot = json.loads((root / "slots" / f"{tick}.json").read_bytes())
    assert slot["minute"] == tick and slot["complete"] is False and "both_books" not in slot
    assert not (root / "minutes" / f"{tick}.jsonl.zst").exists()
    slot_reasons[slot["reason"]] += 1
    if slot["reason"] == "protected_macro_window":
        macro.append(tick)
assert macro == list(range(29939840, 29939860))
print("slots", dict(sorted(slot_reasons.items())))
wanted = {datetime.fromtimestamp(t*60, UTC).strftime("%Y-%m-%dT%H:00Z") for t in hours}
with (pool / "hourly.csv").open(newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["hour_utc"] in wanted]
assert len(rows) == 48
for mode in ("by_30s", "observed"):
    batch = [r for r in rows if r["mode"] == mode]
    assert len(batch) == len(wanted) == 24 and {r["hour_utc"] for r in batch} == wanted
    for r in batch:
        assert r["window_state"] == "full_hour" and int(r["cohort_markets"]) == len(ids)
        assert int(r["elapsed_minutes"]) == 60 and int(r["recorded_minutes"]) == 0
        assert int(r["market_minutes"]) == int(r["unrecorded_market_minutes"]) == 60 * len(ids)
        assert int(r["full_listing_minutes"]) == int(r["complete_book_minutes"]) == 0
        for key in ("empty", "best", "half"):
            assert int(r[key + "_n"]) == 0 and Decimal(r[key + "_rate_denominator"]) == 0
            assert r[key + "_share"] == r[key + "_rate_weighted"] == ""
    print(mode, "hours", len(batch), "missing market-minutes",
          sum(int(r["unrecorded_market_minutes"]) for r in batch))
PY
```

</details>
