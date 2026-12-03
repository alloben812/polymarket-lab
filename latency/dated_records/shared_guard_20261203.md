# 3 декабря. Общий порог хранения остановил сбор датированных рынков

С 03:27:35.301836 UTC цены Google Year in Search и TIME перестали подтверждаться на Mac. Последний сегмент закрыт штатно с причиной `disk_guard`. В нём сохранена последняя подтверждённая рыночная отметка перед разрывом. На отсечке 03:29 UTC подписано 0 токенов из прежних 2 002 по 1 001 рынку. До восстановления подписки и книг проверить новый сигнал, глубину или непрерывность нельзя. После известной выплаты по всем 572 Spotify ни одного открытого рынка этой серии в подписке уже не было.

| Источник | Наблюдаемая граница 3 декабря, UTC | Что сохранено |
|---|---|---|
| Официальные метеопродукты через IEM | 03:27:28.971869 получен ответ №3060, список CLMNYC, HTTP 200. В 03:27:29.188 сохранено `paused / research_disk_quota`. | 298 документов, в том числе 275 ноябрьских. О новых публикациях после последнего успешного опроса судить нельзя. |
| Рыночный WebSocket | 03:27:35.301836 последняя подтверждённая строка. В 03:27:36.540308 записан открытый `gap_start` с причиной `disk_guard`. | 637 закрытых сегментов, 31-й разрыв. Перед остановкой 929 рынков Google и 72 TIME. |
| Каталог Gamma | 03:13:35.833 последняя отметка успешно собранного каталога. В 03:28:36.258 появилась первая строка `Deferred: disk_guard` этого эпизода в журнале каталога. | Новая версия полного каталога при этой попытке не появилась. Статуса отказа издателя эта запись не содержит. |

По собственному замеру в 03:28:04.638 датированные файлы занимали 1 001 213 952 из 1 500 000 000 байт. До порога уведомления 1 200 000 000 оставалось 198 786 048 байт. В общем журнале диска в 03:26:12.721 зарегистрировано 48 484 175 872 байта, в 03:27:47.367 — 48 504 684 544 байта, при 665 960 206 336 свободных байтах на томе. Код проверяет общий предел записи 48 500 000 000 до обращения к источникам. Эти замеры ограничивают интервал пересечения порога, точная миллисекунда по ним неизвестна. [Общие лимиты](../disk_policy.py) · [Проверка перед запросом IEM](iem_http.py) · [Проверка регистратора](service.py)

**Другие сборщики.** RND1 получил `disk_guard` в 03:26:48 и закончил проход с кодом 0. В 115 запечатанных часах основная выборка содержит 126 покупок в 70 матчах: 46 покупок выигравшей стороны (36,51%). Результаты двух альтернатив после комиссии — удержание −$1 315,66, выход через десять минут −$1 183,60. Официальный вывод `INCONCLUSIVE` при требуемых 300 часах. В службе установлены `RunAtLoad` и `KeepAlive.SuccessfulExit=false`, расписания повторного запуска нет. Освобождение места само по себе не запускает процесс. При следующем запуске служба проверит префикс и вернётся к часу №116. C11 записал `disk_pause` в 03:28:01. У C6б в 03:31:29 ещё шёл разбор пятого предварительного часа LoL (6 ноября, 00 UTC), файл категории finance, 17 206 запросов. В опубликованной сводке на эту отсечку четыре часа с частичным покрытием. [Обработка завершения RND1](../round1_fade/service.py) · [Контроль места RND1](../round1_fade/source.py)

## Воспроизведение

Команда читает закреплённый сегмент, журнал разрывов, журнал каталога и последнюю принятую квитанцию IEM. Записи о причине ожидания IEM и его следующей попытке перезаписываются службой. Первая наблюдавшаяся версия статуса сохранена ниже целиком.

```sh
nice -n 10 latency/.venv/bin/python - <<'PY'
import hashlib, json, sqlite3
from pathlib import Path
from latency.book_gate.part_b_net import DATA,transfer_lock
from latency.dated_records.spotify_gap_0832 import HOME, entries, digest
root = HOME.parent
with transfer_lock(DATA):
    f = HOME/"segments/01796268300023190000.jsonl.zst"
    assert digest(f) == "c1e80da5f6678c40ce73b337268daf72a5dbcf3d05c472363714c5b0dd475fe1"
    last = None
    for kind, wall, _, payload in entries(f):
        if kind in ("frame","heartbeat"):
            last = wall
        if kind == "end":
            assert last == payload["confirmed_ns"] == 1796268455301836000 and payload["reason"]=="disk_guard"
    gaps = map(json.loads, (HOME/"gaps.jsonl").read_bytes().splitlines())
    print(next(x for x in gaps if x.get("detected_ns")==1796268456540308000))
    catalogs = map(json.loads, (root/"catalog.out").read_bytes().splitlines())
    print([(x["checked_ms"],x["stage"],x.get("reason")) for x in catalogs if 1796267616036<=x["checked_ms"]<=1796268516258])
    with sqlite3.connect(f"file:{root}/iem/evidence.sqlite?mode=ro",uri=True) as db:
        print(db.execute("select id,received,status,sha from requests where id=3060").fetchone())
    with sqlite3.connect(f"file:{DATA}/disk-observations.sqlite?mode=ro",uri=True) as db:
        print(db.execute("select ns,allocated,free from observations where ns in (1796268372721462000,1796268467367599000) order by ns").fetchall())
    path = Path("latency/dated_records/shared_guard_20261203.md")
    iem = json.loads(path.read_text().rsplit("<!-- IEM-032729 ",1)[1].split(" -->",1)[0])
    raw = (json.dumps(iem,ensure_ascii=False,indent=2)+"\n").encode()
    assert hashlib.sha256(raw).hexdigest()=="1a94346562fac80632762c737234c57a2d696b49dbb0e5f345b23f671c378157"
    print(iem["updated_utc"],iem["reason"],iem["calls_total"],iem["next_poll_utc"])
PY
```

SHA-256 официальной сводки RND1 на 115 часах — `a3fbccbb928861ab42346daa597a304019f2921e518a53d524bd4d079979c881` (`latency/data/round1_fade/report/summary.json`). До комиссий входы стоили $5 004,5702, входные комиссии — $140,752721. По удержанию выиграли 46 из 126 сделок, а положительный результат по модели выхода через десять минут дали 34 из 126. В проверке чувствительности без ранее просмотренных часов осталось 107 покупок в 58 матчах, результаты −$943,22 при удержании и −$1 061,09 при выходе.

<!-- IEM-032729 {"pid":55216,"products":298,"november_products":275,"latest_product":{"correction":false,"decision_protocol_utc":"2026-12-01T13:58:00.000Z","expected_station":"CENTRAL PARK NY","issued_utc":"2026-12-01T13:48:00.000Z","kind":"CLM","november":true,"official_finalization_confirmed":false,"period":"NOVEMBER 2026","pil":"CLMNYC","precip_inches":"5.70","product_id":"202612011348-KOKX-CXUS51-CLMNYC","station":"CENTRAL PARK NY","station_checked":true,"station_relationship":"same station name, finalized NOAA monthly table unverified","station_rule":"Central Park NY","value_status":"numeric","text_sha256":"70cd8d26b018f22aedf0d7300c2b11e76c87e4d133442ef96fc58a0aab9c67e5","first_seen_utc":"2026-12-01T13:50:13.852Z","first_text_seen_utc":"2026-12-01T13:50:13.852Z","first_id_seen_utc":"2026-12-01T13:50:13.852Z","first_poll_sent_utc":"2026-12-01T13:50:13.291Z","first_poll_received_utc":"2026-12-01T13:50:13.852Z","first_poll_server_generated_utc":"2026-12-01T13:50:13.000Z","previous_poll_sent_utc":"2026-12-01T13:45:12.373Z","previous_poll_received_utc":"2026-12-01T13:45:13.014Z","previous_poll_server_generated_utc":"2026-12-01T13:45:12.000Z","last_negative_snapshot_utc":"2026-12-01T13:45:12.000Z"},"stations":["NYC","SEW","SEA"],"calls_total":3060,"coverage":{"NYC":"Central Park NY; finalized monthly table unverified","Seattle":"Seattle WA WFO unverified against Seattle City Area; SeaTac separate","London":"no IEM mapping; Heathrow monthly provisional rain mm is required; source not polled"},"rules_sha256":"fe48fa83cda112a9b59ca3bfe09a8697183b58704e319ebba879d487e0603033","gamma_request_key_sha256":"a3666add2a3790292fe939a0d1349a97c409500d7059e7a2ef5f31e6b9f81136","state":"paused","updated_utc":"2026-12-03T03:27:29.188Z","last_observed":"2026-12-03T02:27:50.437Z","last_poll_utc":"2026-12-03T03:27:28.971Z","november_by_pil":{"CLINYC":60,"CLISEW":61,"CLISEA":60,"CF6NYC":30,"CF6SEW":31,"CF6SEA":30,"CLMSEW":1,"CLMSEA":1,"CLMNYC":1},"missing_monthly":[],"reason":"research_disk_quota","next_poll_utc":"2026-12-03T03:28:59.183Z"} -->
