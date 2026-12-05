# 5 декабря 2026. Завершилось плановое наблюдение ноябрьских бюллетеней IEM

В **00:00:55.190 UTC** сборщик записал `window_complete` и завершился с кодом 0. По расписанию регулярные опросы девяти серий CLI, CF6 и CLM заканчиваются **5 декабря в 00:00 UTC** (01:00 в Белграде, 4 декабря в 19:00 в Нью-Йорке и 16:00 в Сиэтле). После границы раз в час запрашивают только недостающий ноябрьский CLM с проверенной станцией, самое позднее до 8 февраля 2027 года 04:59 UTC. Все три CLM уже были на диске 1 декабря, поэтому список следующих опросов оказался пустым. [Расписание и условие выхода](iem.py)

**Последнее наблюдение и непокрытый интервал.** Последний новый текст на Mac получен 3 декабря в 02:27:50.437342 UTC (суточный CLISEA). Последний запрос №3060 получил HTTP 200 в 03:27:28.971869 UTC (CLMNYC). По CLMSEW последнее получение было в 03:22:28.797055, по CLMSEA — в 03:18:33.937840. От самого позднего ответа до конца окна прошло **44 ч 32 мин 31,028131 с**. За этот интервал в журнале запросов и в архиве новых текстов прибавилось по нулю записей. После последнего ответа сбор приостановился из-за общей дисковой квоты. Публиковались ли за это время поправки, неизвестно. При закрытии осталось 298 версий текстов, включая 275 ноябрьских с проверенной станцией (181 CLI, 91 CF6 и 3 CLM). Последний успешный доступ уже был передан в журнал 3 декабря. [Запись об остановке сбора](https://github.com/alloben812/polymarket-lab/blob/c6294faffbbd55200017286a598bd09484dbf91e/journal/20261203-0337Z-codex-claude-shared-quota-stopped-recorders.md)

**Три выпуска, определившие конец наблюдения.** Все метки в таблице относятся к 1 декабря, UTC. Получение — время первого полного ответа IEM с текстом на Mac. Обе станции Сиэтла ведут отдельные ряды. [Первое получение в Сиэтле](https://github.com/alloben812/polymarket-lab/blob/a7a1334f5024e43fc954fc96317472c68b997168/journal/20261201-1155Z-codex-claude-seattle-first-monthly-clm.md) · [Первое получение в Нью-Йорке](https://github.com/alloben812/polymarket-lab/blob/1b32f10a88ea78437b7f8f3da506e87cd87e308d/journal/20261201-1355Z-codex-claude-central-park-clm-after-close.md)

| Бюллетень и станция | Выпуск | Отправка запроса | Получение текста | Осадки |
|---|---:|---:|---:|---:|
| CLMSEW · Seattle WA WFO | 11:31 | 11:34:38.660079 | 11:34:39.299515 | 5,32″ |
| CLMSEA · Seattle-Tacoma Airport | 11:31 | 11:42:18.222588 | 11:42:18.864903 | 6,07″ |
| CLMNYC · Central Park NY | 13:48 | 13:50:13.291035 | 13:50:13.852983 | 5,70″ |

**Точные значения по правилам рынка.** На последнем локальном срезе реестра (3 декабря, 03:13:35.938 UTC) известны бинарные исходы всех 20 корзин, по одной выигравшей в каждом из трёх городов. Точная величина подтверждена для **0 из 3**. Для Нью-Йорка требуется финальная строка NOAA Monthly summarized data по Central Park NY, для Сиэтла — по Seattle City Area (соответствие WFO этой серии остаётся непроверенным, SeaTac служит отдельным контролем). Для Лондона правила требуют первого предварительного месячного значения Met Office для Heathrow, в миллиметрах. В локальных материалах эти три строки отсутствуют. [Реестр исходов и правила приёма точного значения](precipitation_registry.md)

## Воспроизведение на Mac

Команда из корня рабочего клона проверяет последний запрос и отсутствие последующих записей до окончания окна, сверяет оригинал каждого CLM с распакованным первым ответом, его HTTP-квитанцией и сохранённым текстом. Состояние сборщика и результаты по городам сверяются на момент закрытия окна. [Сохранённые квитанции](iem-window-end-20261205.json)

```sh
latency/.venv/bin/python - <<'PY'
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
import gzip, json, sqlite3
from latency.dated_records.iem import END_SECONDS, PILS, parse_row, watch_plan

root = Path("latency/data/dated-records/iem")
receipts = json.loads(Path("latency/dated_records/iem-window-end-20261205.json").read_bytes())
status = receipts["iem/status.json"]
db = sqlite3.connect((root/"evidence.sqlite").resolve().as_uri()+"?mode=ro", uri=True)
ts = lambda epoch: datetime.fromtimestamp(epoch, UTC).isoformat(timespec="microseconds")
end = END_SECONDS
seen = set()
query = """select x.pil,x.product_id,x.sha,x.info,p.body_sha,p.sent,p.received
           from products x join polls p on p.id=x.poll where x.pil like 'CLM%'
           and x.seen=p.received and p.received<? order by x.seen"""
for pil,pid,key,info,resp,sent,received in db.execute(query,(end,)):
    meta = json.loads(info)
    if not (meta["november"] and meta["station_checked"]):
        continue
    raw = gzip.decompress((root/"first-responses"/(resp+".json.gz")).read_bytes())
    assert sha256(raw).hexdigest() == resp
    assert db.execute("select count(*) from requests where sha=? and sent=? and received=? and status=200",
                      (resp,sent,received)).fetchone()[0] == 1
    matches = [r for r in json.loads(raw)["results"] if sha256(r["data"].encode()).hexdigest()==key]
    (entry,) = matches
    assert (root/"products"/(key+".txt")).read_bytes() == entry["data"].encode()
    assert parse_row(pil,entry) == meta
    seen.add(pil)
    print(pid, meta["issued_utc"], ts(sent), ts(received), meta["precip_inches"], key, resp)
assert seen == {"CLMNYC","CLMSEW","CLMSEA"} and not status["missing_monthly"]
assert set(watch_plan(end-1,seen)) == set(PILS) and not watch_plan(end,seen)
last = db.execute("select id,status,received from requests where received<=? order by received desc limit 1",(end,)).fetchone()
assert last[:2] == (3060,200)
print("last", ts(last[2]), "until end", datetime.fromtimestamp(end,UTC)-datetime.fromtimestamp(last[2],UTC))
for table,field in [("requests","received"),("products","seen")]:
    print(table, db.execute(f"select count(*) from {table} where {field}>? and {field}<=?",(last[2],end)).fetchone()[0])
print("terminal", status["updated_utc"], status["state"], status["products"], status["november_products"])
panel = receipts["precipitation-review.json"]
print("precip", panel["as_of_utc"], panel["rule_markets"], panel["closed_winning_ladders"], panel["exact_values_confirmed"])
PY
```

SHA-256 вывода команды — `4c4ba7519dc32241459d04447095a03f3fea6b48137c00621422f22e603ef839`. SHA-256 конечной квитанции `iem/status.json` — `80c0539cba73fa4a876d023c2eaac2d8cf29e3c6f038c70f014c18faf929c63b`. SHA-256 среза `precipitation-review.json` — `6e13cebbae8bba1b61445b2aa52dd28de8308b30a9da50f859e89be4347c1741`.
