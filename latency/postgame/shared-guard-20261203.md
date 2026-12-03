# Спортивная запись 5.11 прекратилась в 03:27:49 UTC при достижении лимита 48,5 ГБ

3 декабря 2026 года последнее сообщение рынка 5.11 пришло в **03:27:49.941565 UTC**. Через **1,905341 с**, в 03:27:51.846906, регистратор поставил метку `disk_guard` и закрыл файл. На входе были подтверждены обе стороны стакана у 151 рынка, после метки — у 0 из 151. Следующий снимок статуса зафиксировал 48 504 750 080 байт исследовательских данных при лимите 48 500 000 000. Независимый замер диска в 03:26:12.721462 показывал 48 484 175 872 байта, в 03:27:47.367599 — 48 504 684 544. Во втором замере на томе ещё было 665 960 206 336 свободных байтов. Точный физический момент пересечения между наблюдениями неизвестен.

| Служба | Что произошло по локальным квитанциям, UTC |
|---|---|
| Техническая запись BTC 5.3 | В 03:27:33.188 служба измерила 48 501 129 216 байт. Последний кадр Polymarket пришёл в 03:27:33.180, сделка Binance №6944736812 — в 03:27:31.249 (биржевая метка 03:27:31.189). В конце файла записан `stop` в 03:27:33.194, в 03:27:33.217 журнал сессии указал `disk`. В 03:28:34.565 служба всё ещё ожидала свободной квоты. |
| Спортивный регистратор 5.11 | Последний запечатанный файл №5718 содержит изменения цены, затем запись об остановке. В 03:28:04.978 статус показывал `disk_guard`, открытого файла нет. Эта запись открывает 27-й глобальный пробел. |
| Бумажный движок и каталог 5.11 | Движок в состоянии `following` обработал файл №5718. Последнее завершённое обновление каталога — 03:26:48.367, 151 доступный для записи рынок. Следующий цикл начался в 03:31:49.187, в 03:31:50.147 отложен по `disk_guard`. Дальнейшие покупки, цены и официальные исходы из этого среза неизвестны. |
| Спортивные и другие источники 4.4 | Уже открытый сегмент `1796268106640` закрылся в 03:31:47.692 без зарегистрированных ошибок. Защита остановила следующий цикл в 03:31:47.873. |
| Сканирование истории | RND1 зафиксировал `disk_guard` в 03:26:48 при 115 обработанных часах. Его проверка учитывает и ожидаемый размер загрузки. C11 записал `disk_pause` в 03:28:01. C6б продолжал обрабатывать час LoL 06.11 00 UTC: между 03:32:41 и 03:34:32 счётчик запросов вырос с 17 234 до 17 259. |

## Что произошло с бумажными заявками

У 196 заявок по 41 разному рынку потеряна возможность наблюдать остаток исполнения. До отметки у 193 из этих заявок куплено ноль долей, у трёх известна частичная покупка. Числа по каждой модели приведены отдельно. Резерв по $50 на заявку включает известные затраты. Ни одной выплаты или проводки убытка сама остановка не вызвала. Колонка справа показывает ещё 10 заявок на трёх рынках, которые уже исполнились полностью и ожидали исхода.

| Банк | Лимит | Очередь | С неизвестным остатком | Их резерв | Ранее куплено в этих заявках | Полностью куплены до разрыва |
|---:|---:|---|---:|---:|---|---:|
| $1 000 | 0,990 | Консервативная | 10 | $500 | 0 | 0 |
| $1 000 | 0,990 | С оценкой отмен | 9 | $450 | 0 | 1 |
| $1 000 | 0,995 | Консервативная | 13 | $650 | 0 | 1 |
| $1 000 | 0,995 | С оценкой отмен | 13 | $650 | 0 | 1 |
| $5 000 | 0,990 | Консервативная | 41 | $2 050 | 0 | 1 |
| $5 000 | 0,990 | С оценкой отмен | 40 | $2 000 | 10 YES «Коринтианс» за $9,90 | 2 |
| $5 000 | 0,995 | Консервативная | 35 | $1 750 | 22,5 NO «Флуминенсе» за $22,3875 | 2 |
| $5 000 | 0,995 | С оценкой отмен | 35 | $1 750 | 22,5 NO «Флуминенсе» за $22,3875 | 2 |

Полные покупки относятся к «Индиана Пэйсерс» (6 модельных заявок), YES «Сантос» (2) и NO «Мирасол» (2). При ограничении $50 модель купила 50,50 доли по 0,990 или 50,25 по 0,995 и высвободила остаток округления $0,00500 или $0,00125 соответственно. Для расчёта прибыли нужен официальный исход. Альтернативные счета и очереди дают отдельные сценарии.

## Воспроизведение

[Зафиксированные поля служебных квитанций и последние идентификаторы рынков](shared-guard-20261203-status.json), SHA-256 `54000218b20883c9778858e9725a2b5c56faf4f42989ccabf50533a10055b206`. Сжатый спортивный файл имеет SHA-256 `d93a2f853e00b31e98a84070391d7585a1af17bea1d2284a9a363369e2985673`. Поле `segments.sha` содержит отдельный хеш канонической последовательности событий движка, `e691d6f046909c1e8d7820c44c2750fd013025b87070cb967f414310dbacd16d`. Это различие также уточнено в [отчёте за вторые сутки](second-day-20261203.md). Проверка читает оба исходных файла под общей блокировкой, затем сравнивает только записи, известные к метке разрыва.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.forward_paper.minute_io import read_minute
from latency.postgame.first_fill import ROOT, read_evidence
from latency.run import DATA

sport = '01796268450033904000.jsonl.zst'
btc = DATA / 'forward-paper/raw/29937807.1796137803579.jsonl.zst'
status = Path('latency/postgame/shared-guard-20261203-status.json').read_bytes()
print('status', sha256(status).hexdigest())
with transfer_lock(DATA):
    rows, hashes = read_evidence(ROOT, [(sport, i) for i in range(22109,22113)])
    print('sports', hashes[sport], [(r['kind'],r.get('recv_ns'),r.get('detected_ns')) for r in rows.values()])
    with read_minute(btc) as stream:
        frames = [json.loads(line) for line in stream]
    print('BTC', sha256(btc.read_bytes()).hexdigest(), sorted(Counter(r['type'] for r in frames).items()))
    for kind in ['market','binance','stop']:
        r = next(r for r in reversed(frames) if r['type'] == kind)
        detail = r['data'] if kind == 'binance' else {}
        print(kind, r['ts_ms'], detail.get('t'), detail.get('T'))

g = 1796268469941565000
with sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True) as db:
    db.execute('BEGIN')
    print('engine', db.execute('SELECT sha,through FROM segments WHERE id=?',(sport,)).fetchone())
    print('meter', db.execute('SELECT state FROM capture_meter WHERE name=?',(sport,)).fetchone()[0])
    events = list(db.execute('SELECT cid,kind,cell,body FROM audit WHERE segment=? AND at_ns=? ORDER BY seq',(sport,g)))
    print('groups',[(k,sum(e[1]==k for e in events),len({e[0] for e in events if e[1]==k})) for k in sorted({e[1] for e in events})])
    slug = {i['condition_id']:i['slug'] for i in json.loads(status)['identities']}
    for cell in sorted({v[2] for v in events if v[2]}):
        pending = [(cid,Decimal(json.loads(b)['known_filled'])) for cid,k,c,b in events if c==cell and k=='censored']
        ended = [(slug[cid],json.loads(b)['filled'],json.loads(b)['released']) for cid,k,c,b in events if c==cell and k=='order_end']
        print(cell,len(pending),len(pending)*50,[(slug[cid],str(q)) for cid,q in pending if q],ended)
with sqlite3.connect((DATA/'disk-observations.sqlite').as_uri()+'?mode=ro',uri=True) as db:
    print('disk',list(db.execute('SELECT ns,allocated,free FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns',(1796268372721462000,1796268467367599000))))
PY
```

Два запуска дали побайтно одинаковый вывод, SHA-256 `8af70d33b2ec2c1d29eac170022df872351b12964c8b0ccbcbbd54a433eef9f9`. Для последней сырой минуты BTC SHA-256 `dd149cb6a3ccb78ea88b50c565400b8388c1705c8e3944281caeb2f9b174f646`.
