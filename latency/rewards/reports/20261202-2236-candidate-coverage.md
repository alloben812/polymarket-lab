# Почему число открытых рынков с пустой полосой награды упало с 326 до 13

На трёх снимках Polymarket 2 декабря число подтверждённо открытых рынков с нулевым наблюдаемым баллом конкурентов и ставкой от $20 в день последовательно составило **326, 13 и 276**. Проверка по идентификаторам показала, что у **210 одних и тех же рынков** в первом и третьем снимках открытость подтвердилась, а в среднем наблюдении данных об активности не хватило. Во всех трёх снимках у этих 210 рынков конкуренция в полосе была измерена и равнялась нулю.

| Данные Mac, UTC | 22:16 | 22:26 | 22:36 |
|---|---:|---:|---:|
| Рынки в списках наград | 8 932 | 8 921 | 8 892 |
| Получены обе книги | 8 931 | 8 639 | 8 891 |
| Получены карточки Gamma | 8 919 | 39 | 916 |
| Есть расчёт балла и размера залога для ранжирования | 7 827 | 7 616 | 7 840 |
| Из ранжируемых статус «открыт» подтверждён | 7 724 | 35 | 850 |
| Ставка от $20 и нулевой наблюдаемый балл конкурентов | 340 | 325 | 320 |
| Из них подтверждены открытыми | 326 | 13 | 276 |
| Из них активность неизвестна | 0 | 297 | 29 |
| Открыты и отвечают всем фильтрам корзины | 77 | 10 | 63 |
| Публичный суточный пул подтверждённых открытых рынков с нулевым баллом | $13 087 | $1 079 | $11 184 |

Чтобы установить статус «открыт», сборщик проверяет записанный срок рынка и четыре признака из карточки Gamma — активность, отсутствие закрытия, возможность принимать заявки и наличие стакана. В 22:26 у 8 882 рынков отсутствовал ответ Gamma, хотя оба списка наград были прочитаны до конца и сохранились 8 639 пар стаканов. В 22:36 у 6 879 из 7 840 ранжируемых рынков активность оставалась неизвестной. У 108 наступил ранее опубликованный срок, у трёх срок был неизвестен. [Правило определения активности](../quoter_selection.py) · [Расчёт показателей панели](../panel_candidates.py)

Из 315 рынков, исчезнувших из открытого списка с нулевым баллом между 22:16 и 22:26, 266 перешли в группу с неизвестной активностью. Из 264 добавившихся к 22:36 рынков у 226 ранее была неизвестна активность. Среди 210 рынков, прошедших весь путь в обе стороны, у 98 оставалась прежней и публичная ставка. Суммарный суточный пул этой группы во всех трёх снимках равнялся $4 177. На последнем снимке из этих 98 рынков 31 удовлетворял всем фильтрам корзины.

Эти суммы показывают опубликованные ставки по всем участникам. В учтённых минутах 22:22–22:36 ни на одном бумажном счёте А, Б или В новых торговых проводок не было. Статус между снимками у рынков с пропущенной карточкой остаётся неизвестным. [Снимок 22:16](https://github.com/alloben812/polymarket-lab/blob/e84e64f0ade618edb1d6ba97f4d31ebb0d744a42/latency/codex-status.json) · [22:26](https://github.com/alloben812/polymarket-lab/blob/5044dd1543bf449299768996f564be0741ddcdb4/latency/codex-status.json) · [22:36](https://github.com/alloben812/polymarket-lab/blob/bb943cd9afe7481b541376ef8fadd152d4b89062/latency/codex-status.json)

## Воспроизведение

В корне рабочего клона команда проверяет все опубликованные агрегаты по трём сжатым минутным записям. Затем сопоставляет идентификаторы и ставки одного и того же рынка.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from datetime import datetime
import json
import subprocess
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.capture import ROOT
from latency.rewards.panel_candidates import fresh_book, market_state, rank_and_summary
from latency.rewards.quoter_selection import read_snapshot

def millis(stamp):
    return round(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() * 1000)

def snapshot(revision):
    doc = json.loads(subprocess.check_output(["git", "show", revision + ":latency/codex-status.json"]))
    panel = doc["reward_candidates"]
    now = millis(panel["as_of_utc"])
    finished = millis(panel["snapshot_completed_utc"])
    tick = millis(panel["snapshot_minute_utc"]) // 60_000
    receipt = json.loads((ROOT / "slots" / f"{tick}.json").read_bytes())
    assert receipt["finished_ms"] == finished
    with transfer_lock(DATA):
        snap = read_snapshot(ROOT / "minutes" / f"{tick}.jsonl.zst", tick, finished)
    rows = snap["markets"]
    _, summary = rank_and_summary(rows, now, snap["list_complete"], finished)
    assert summary == panel["summary"]
    zeros = {cid: (market_state(r, finished), r["rate"], r["eligible"])
             for cid, r in rows.items()
             if r["rate"] >= 20 and fresh_book(r, now) and r.get("observed_competitor") == 0}
    print(panel["snapshot_minute_utc"], "Gamma", receipt["gamma_markets"], "listed", receipt["eligible"],
          "zero", len(zeros), "confirmed open", summary["zero_open_markets"], "eligible", summary["zero_open_basket_eligible_markets"])
    return zeros

early, middle, late = map(snapshot, ("e84e64f0ade618edb1d6ba97f4d31ebb0d744a42", "5044dd1543bf449299768996f564be0741ddcdb4", "bb943cd9afe7481b541376ef8fadd152d4b89062"))
def compare(a, b):
    opened = {cid for cid, r in b.items() if r[0] == "open" and a.get(cid, ("absent",))[0] != "open"}
    closed = {cid for cid, r in a.items() if r[0] == "open" and b.get(cid, ("absent",))[0] != "open"}
    by_before = Counter(a.get(cid, ("outside_zero_set",))[0] for cid in opened)
    by_after = Counter(b.get(cid, ("outside_zero_set",))[0] for cid in closed)
    print("open additions", len(opened), sorted(by_before.items()), "removals",len(closed),sorted(by_after.items()))
compare(early, middle)
compare(middle, late)
same = {cid for cid in early.keys() & middle.keys() & late.keys() if
        (early[cid][0], middle[cid][0], late[cid][0]) == ("open", "unknown_activity", "open")}
rates = {cid for cid in same if early[cid][1] == middle[cid][1] == late[cid][1]}
print("open/unknown/open", len(same), "same published rate", len(rates), "pool per day", sum(late[c][1] for c in rates), "eligible in last", sum(late[c][2] for c in rates))
PY
# 22:16  Gamma 8919  listed 8932  zero 340  confirmed open 326  eligible 77
# 22:26  Gamma   39  listed 8921  zero 325  confirmed open  13  eligible 10
# 22:36  Gamma  916  listed 8892  zero 320  confirmed open 276  eligible 63
# open/unknown/open 210 same published rate 98 pool per day 4177.0 eligible in last 31
```
