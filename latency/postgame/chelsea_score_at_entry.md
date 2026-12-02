# Модель купила против «Челси» за 5 минут 17 секунд до сообщения о финале

В матче «Челси» — «Кристал Пэлас» два варианта с банком $5 000 купили по 50,25 доли NO на победу «Челси». Спортивное табло Polymarket передало на Mac ещё два промежуточных счёта после покупки и только затем финальный счёт 2:1. Площадка рассчитала контракт в YES. Каждая модель потеряла $49,99875. [Сделка, комиссии и расчёт отдельных счетов](first_confirmed_loss_2149.md)

| Событие | Время UTC по записи Mac | После бумажной покупки |
|---|---:|---:|
| Наступил порог допуска футбольного рынка, 105 минут от планового начала в 19:30 | 21:15:00 | — |
| Выполнено условие цены в стакане, появился сигнал NO | 21:20:37.250445 | — |
| Бумажные заявки поставлены по $0,995 | 21:20:38.250445 | — |
| Публичная сделка дала полное модельное исполнение | 21:20:49.593096 | 0 |
| Табло передало 1:1, матч отмечен как продолжающийся | 21:23:01.464 | 2 мин 11,871 с |
| Табло передало 2:1, матч ещё отмечен как продолжающийся | 21:24:26.496 | 3 мин 36,903 с |
| Табло передало 2:1 с отметкой окончания | 21:26:06.599 | 5 мин 17,006 с |

В этом эксперименте футбол допускается через 105 минут от планового начала. Отдельно сигнал требует, чтобы пять минут подряд ровно у одной стороны лучший спрос был не ниже $0,98. Оба условия выполнились до того, как табло сообщило победителя. Ни в одном из трёх сообщений табло не указано время самого события. По записи можно измерить порядок получения сообщений, а точная минута голов на поле остаётся неизвестной. [Правило постановки](engine.py) · [Обработка финальной отметки табло](../sources/feeds.py)

Команда из корня рабочей ветки сверяет один и тот же контракт и токены в двух записях, проверяет исходный спортивный канал и считает интервалы от проводки исполнения до каждого счёта.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal
from hashlib import sha256
import gzip, json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.engine import SPORT_MIN
from latency.postgame.first_fill import ROOT, utc
from latency.run import DATA

segment = "1796246405937"
folder = DATA / "sources" / segment
receipt = json.loads((folder.parent / "reduced" / (segment + ".json")).read_bytes())
with transfer_lock(DATA):
    manifest = (folder / "manifest.json").read_bytes()
    sports = (folder / "sports.jsonl.gz").read_bytes()
assert sha256(manifest).hexdigest() == receipt["manifest_sha256"]
assert sha256(sports).hexdigest() == receipt["files"]["sports.jsonl.gz"]
market, = [m for m in json.loads(manifest)["markets"]
           if m["slug"] == "epl-che-cry-2026-12-02-che"]
cid, tokens = market["condition_id"], market["tokens"]
with sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True) as db:
    events = db.execute(
        """SELECT kind,at_ns,body FROM audit WHERE cid=?
           AND (cell IS NULL OR cell='5000|0.995|conservative')
           AND kind IN ('signal','placed','eligible_print','settled')
           AND at_ns<=? ORDER BY at_ns""", (cid, 1796248153802331000),
    ).fetchall()
    eligible, = db.execute("SELECT body->>'$.eligible_ns' FROM markets WHERE cid=?", (cid,)).fetchone()
assert eligible == (market["scheduled_ms"] + SPORT_MIN["soccer"] * 60_000) * 1_000_000
assert [k for k, _, _ in events] == ["signal", "placed", "eligible_print", "settled"]
signal, placed, fill, settled = (json.loads(body) for _, _, body in events)
assert signal["side"] == placed["side"] == tokens["No"]
assert Decimal(fill["fill"]) == Decimal("50.25") and settled["winner"] == tokens["Yes"]
paid = events[2][1]
print(utc(eligible), [(kind, utc(ns)) for kind, ns, _ in events])
rows = [json.loads(line) for line in gzip.decompress(sports).splitlines()]
facts = [r["f"] for r in rows if r["t"] == "fact" and r["f"]["condition_id"] == cid]
assert [f["key"] for f in facts] == ["90114193/(1, 1)/False", "90114193/(2, 1)/False", "90114193/(2, 1)/True"]
for f in facts:
    assert f["outcome"] == "Yes" and f["token"] == tokens["Yes"] and f["source_ms"] is None
    ns = f["received_ms"] * 1_000_000
    print(f["key"], utc(ns), Decimal(ns - paid) / 1_000_000_000)
PY
```

SHA-256 вывода — `8e13daa3f9ea91cf272c462a9dc6b9717767219f66934d62d64de916aa58ae23`.
