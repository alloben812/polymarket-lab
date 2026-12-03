# Футбол. В 104-м архивном часе все три покупки принесли убыток

6 сентября 2026, 14:00–15:00 UTC. Основное правило с подтверждением сигнала за 5 секунд и задержкой исполнения 1 секунду дало три покупки по $50 в двух матчах. Восстановленные лучшие цены покупки и продажи совпали с контрольными котировками на всех трёх входах. Комиссия при покупке составила $6,40421. Удержание до исхода дало **−$156,40**, продажа через десять минут по расчётной книге — **−$92,71**. Каждая колонка показывает отдельный способ закрыть те же позиции.

| Вход, UTC | Выбранный контракт | Лучшее предложение / средняя цена | Доли | Удержание, $ | Через 10 мин, $ |
|---|---|---:|---:|---:|---:|
| 14:11:02.485 | NO на победу Майнца в матче с Гамбургом | 0,16 / 0,169087 | 295,71 | −52,08 | −32,34 |
| 14:11:22.077 | YES на ничью Гамбург — Майнц | 0,11 / 0,110000 | 454,55 | −52,23 | −26,23 |
| 14:18:46.473 | YES на ничью Труа — Страсбург | 0,15 / 0,159130 | 314,21 | −52,10 | −34,14 |

Первая и вторая покупки зависели от результата одного и того же матча. Оба матча впервые появились среди матчей с покупками основной выборки. Все три контракта рассчитались против купленной стороны.

| Основная выборка | Покупки | Матчи с покупками / все проверенные | Удержание, $ | Через 10 мин, $ |
|---|---:|---:|---:|---:|
| 103 часа | 120 | 65 / 155 | −1 073,42 | −1 060,52 |
| 104 часа | 123 | 67 / 157 | −1 229,82 | −1 153,23 |

Для всех 123 покупок известны обе оценки. Последний час входит в зарегистрированную выборку. Ранее его уже читали как соседний час в отдельной футбольной проверке. После исключения заранее отмеченных пересечений остаются 96 из 104 часов, 104 покупки в 55 из 130 матчей, **−$857,39** при удержании и **−$1 030,71** через десять минут. В отдельной обучающей выборке новый час добавил четыре покупки по одному матчу Эвертон — Манчестер Юнайтед, +$176,29 при удержании и −$13,37 через десять минут. Протокольный вердикт **INCONCLUSIVE**: до минимальных 300 часов осталось 196. [Предыдущие четыре покупки в основном правиле](hours-101.md)

### Воспроизведение

Из корня рабочего клона. Команда проверяет контрольные суммы первых 103 и 104 часов в зафиксированном порядке, каталог, три манифеста файлов и квитанции 591 диапазона для нового часа. SHA-256 квитанции часа `d9579f9c9139eaaa3c1ad454447399d842b7bc97caaf98fc6629a4fbf4739fb3`; время записи 3 декабря 00:27:46 UTC.

```sh
latency/.venv/bin/python - <<'PY'
from hashlib import sha256
import json
from latency.book_gate.part_b_net import transfer_lock
from latency.round1_fade.audit.hours_21_23 import audit
from latency.round1_fade.audit.hours_59_60 import hour_details
from latency.round1_fade.report import DATA

root = DATA/'round1_fade'
with transfer_lock(DATA):
    a = audit(previous=103, through=104,
              previous_sha='06d57399e43efab90cb82dbed4d9c381fb6354844ecbd7441825e28156766389',
              through_sha='b25d9fb0055dcfc364b1593f4bf55876e996981d95aed6875f1b8035cdbbca1f')
    receipt, = a['receipts']
    assert receipt['sha256'] == 'd9579f9c9139eaaa3c1ad454447399d842b7bc97caaf98fc6629a4fbf4739fb3'
    hour = json.loads((root/'hours'/(receipt['hour']+'.json')).read_bytes())
    proof = hour['provenance']
    ranges = sorted({tuple(json.loads(line)) for line in (root/'evidence'/proof['range_receipt']).read_bytes().splitlines()})
    assert len(ranges) == proof['verified_ranges'] == 591
    assert sha256(json.dumps(ranges).encode()).hexdigest() == proof['range_manifest_sha256']
    for h, files in proof['files'].items():
        m = json.loads((root/'manifests'/(h+'.json')).read_bytes())
        assert [[f['file'],f['sha256']] for f in m['files']] == files
        assert m['manifest_sha256'] == proof['manifests'][h]
    print(json.dumps(dict(receipt=receipt, detail=hour_details(receipt), prior=hour['prior_read_sources'],
                          primary=a['primary'], separate=a['without_known_prior_reads'],
                          coverage=a['coverage']),sort_keys=True,ensure_ascii=False))
PY
```

SHA-256 результата команды — `ff9dcedffb1d1c5ea7f2609d4a68006ebd911d07f880681ab418599399d5fce4`.
