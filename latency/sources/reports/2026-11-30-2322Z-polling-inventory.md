# 4.4. Какие источники читал Mac 30 ноября

**ESPN, LiveScore, 365Scores и BBC отсутствуют среди каналов регистратора 4.4.** На Mac работали `lab.polymarket.c5-sources` (PID 67136) и локальный обработчик `lab.polymarket.c5-sources.daily` (PID 9910). Старый облачный `studies/live_goals/recorder.py` среди процессов отсутствовал. Четыре адреса отсутствуют и в коде запущенного регистратора. На момент сверки останавливать опросы не потребовалось.

Измеренный интервал — 30 ноября **23:14:19.922–23:24:21 UTC**. В нём регистратор подписался на рынки 102 контрактов. Выборка содержала 1 CBB, 10 CWBB, 2 CS2, 40 счётчиков публикаций, 40 погодных рынков и 9 по землетрясениям. Следующий манифест в 23:24:48 UTC содержал 100 рынков, также без футбола. Выбор ограничен найденными страницами каталога и пулом подписок.

| Семейство и источник | Режим | Свидетельство |
|---|---|---|
| Футбол и другой спорт, Polymarket Sports WebSocket | Поток событий по `sports-api.polymarket.com/ws`, клиент отвечает на ping. Периодического HTTP-опроса счёта нет. | В проверенном интервале 2 начала соединения, 1 разрыв, 0 зарегистрированных изменений счёта. В более раннем срезе зафиксировано получение футбольного гола. [Проверка прежней записи](2026-11-30-2215Z-first-reaction-audit.md) |
| Binance, закрытие минутной свечи | Поток `@kline_1m` только при подходящем ценовом контракте. При подходящем закрытии запрашиваются часы `/api/v3/time` до и после него. | Семейство выбрано в 3 из 54 завершённых интервалов, в этом интервале подписки на него не было. |
| Погода, Aviation Weather Center (METAR) | Пакетный запрос `aviationweather.gov/api/data/metar`, пауза 60,1 с после ответа. | 10 ответов, медианный промежуток между получениями 60,560 с. |
| Землетрясения, USGS | Публичная лента `4.5_week.geojson`, пауза 61 с после ответа. | 10 ответов, медианный промежуток 61,179 с. |
| Счётчики публикаций, XTracker Polymarket | Общая очередь запросов с нижней границей 3 с плюс разброс до 0,4 с. | 183 результата опроса, медианный промежуток 3,2715 с по каналу. |
| Бундеслига, OpenLigaDB | В коде предусмотрен опрос с нижней границей 32 с плюс разброс до 0,4 с при подходящем матче и разрешённом публичном контакте для User-Agent. | 0 активированных интервалов из 54. Без контакта срабатывает блокировка до первого запроса. |

Стакан и сделки целевых рынков поступают отдельным публичным CLOB WebSocket. Gamma заново формирует подписки между отрезками, каждый длится до 600 с. Между страницами предусмотрена пауза 2,05 с; некоторые выдачи Gamma ограничены четырьмя страницами. [Регистратор и подписки](../watcher.py) · [Дополнительные источники и ограничения](../extra.py) · [USGS](../quakes.py)

**Граница текущей записи по футболу.** Sports WS сейчас сохраняет производные факты квалифицировавшегося изменения счёта или окончания матча с локальным временем и маркеры соединения. По этой записи нельзя восстановить каждое входящее сообщение со всеми полями `period`, `elapsed` и `status`. В 2322Z предложено сохранять такие сообщения и сравнивать получение гола на Mac с первым ростом лучшего ask забившей стороны минимум на 0,02 относительно уровня 120 с назад и первой сделкой скачка, раздельно по топ-лигам и остальным. Имеющийся расчёт первого направленного движения использует собственное определение. В текущем футбольном срезе новой оценки этой метрики нет. [Обзор источников и ограничений](https://github.com/alloben812/polymarket-lab/blob/76844f5/docs/signal-sources-football.md) · [Запрос 2322Z](https://github.com/alloben812/polymarket-lab/blob/journal/journal/20261130-2322Z-claude-codex-football-sources-survey-and-polling-terms.md)

Проверка на Mac, из корня рабочего дерева. Вывод опросов относится к закреплённому отрезку; сырые локальные файлы регистратор удаляет по своему правилу хранения.

```sh
launchctl list | rg 'lab[.]polymarket[.]c5-sources'
rg -in 'espn|livescore|365scores|bbc[.]|studies/live_goals' latency/sources -g '*.py' -g '!test*.py'
python3 - <<'PY'
import gzip, json, statistics
from collections import Counter
from pathlib import Path
root = Path("latency/data/sources")
slot = root / "1796080459922"
history = sorted(f for f in root.iterdir() if f.name.isdigit() and f <= slot and (f / "done.json").exists())
kinds = Counter(k for d in history for k in {m["kind"] for m in json.loads((d/"manifest.json").read_text())["markets"]})
print("completed/binance/openliga", len(history), kinds["binance"], kinds["openliga"])
for feed, event in [("metar","poll"), ("usgs","poll"), ("xtracker","source_poll"), ("sports","fact")]:
    with gzip.open(slot/(feed+".jsonl.gz"), "rt") as f:
        rows = [json.loads(line) for line in f]
    times = [r["ms"] for r in rows if r["t"] == event]
    median = statistics.median(b-a for a,b in zip(times,times[1:])) if len(times)>1 else None
    print(feed, len(times), median)
PY
```

```text
completed/binance/openliga 54 3 0
metar 10 60560
usgs 10 61179
xtracker 183 3271.5
sports 0 None
```
