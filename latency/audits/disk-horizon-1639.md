# Поместятся ли вторые сутки спортивной записи

К 16:39 UTC 2 декабря данные занимали 40 604 856 320 байт. До защитного порога 48,5 ГБ оставалось 7 895 143 680 байт. За предыдущие 15 минут суммарный объём уменьшился на 245 460 992 байта. Замер учитывает все файлы проекта в `latency/data` и сам по себе не указывает, какие файлы дали эту разницу.

Вторые спортивные сутки заканчиваются 3 декабря в 03:14:01.532 UTC. В 16:24 ни один из трёх темпов записи не позволял дойти до этой границы. В 16:39 двенадцатичасовая оценка впервые после [среза 15:24](disk-horizon-1524.md) дала небольшой запас. Остальные две по-прежнему указывают на остановку части регистраторов до конца вторых суток.

| Окно | Темп, ГБ в сутки | Время достижения 48,5 ГБ 3 декабря, UTC | Относительно конца спортивных суток | Запас (+) или дефицит (−) на границе |
|---|---:|---:|---:|---:|
| 6 ч | 20,04 | 02:06:27 | на 1 ч 07 мин 34 с раньше | −940 МБ |
| 12 ч | 17,81 | 03:17:31 | на 3 мин 29 с позже | +43 МБ |
| 24 ч | 18,07 | 03:08:18 | на 5 мин 44 с раньше | −72 МБ |

Каждая строка предполагает, что чистый прирост продолжится с тем же средним темпом. Все три расчётных времени следуют за полуночным закрытием вторых суток бумажных счетов Б и В. [Какие службы приостанавливаются на пороге](disk-horizon-0226.md)

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime
from latency.audits.disk_horizon_0226 import report
from latency.audits.disk_horizon_0455 import CUTOFFS

sport = datetime.fromisoformat(CUTOFFS["sport_5_11"])
for ns in (1796228649987120000, 1796229550224285000):
    result = report(end_ns=ns)
    available = result["guard_bytes"] - result["allocated_bytes"]
    seconds = (sport - datetime.fromisoformat(result["observed_utc"])).total_seconds()
    print(result["observed_utc"], result["allocated_bytes"], available)
    for row in result["scenarios_at_unchanged_net_growth"]:
        slack = available - row["bytes_per_day"] * seconds / 86400
        print(row["baseline_hours"], row["projected_guard_utc"], round(slack))
PY
```
