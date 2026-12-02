# 2 декабря, 15:24 UTC. До защитного порога осталось 8,49 ГБ

В 15:24:10.695 UTC данные занимали 40 007 667 712 байт. До порога 48,5 ГБ оставалось 8 492 332 288 байт. До окончания вторых суток спортивной записи в 03:14:01 UTC 3 декабря оставалось 11 ч 50 мин. Чтобы дойти до этой отсечки, средний чистый прирост должен укладываться в 17,23 ГБ в сутки.

| Окно базы | Измеренный чистый прирост, ГБ/сутки | Порог при сохранении этого темпа, UTC 3 декабря | До конца вторых суток спорта | Расчётная нехватка к отсечке |
|---|---:|---:|---:|---:|
| 6 ч | 20,62 | 01:17 | 1 ч 57 мин | 1,67 ГБ |
| 12 ч | 18,83 | 02:14 | 1 ч 00 мин | 0,79 ГБ |
| 24 ч | Нет сопоставимого замера | — | — | — |

Для суточной оценки предыдущий замер пришёлся на 14:52:04 UTC 1 декабря — на 32 мин 7 с раньше нужного времени. Допуск составляет 30 минут. Поэтому текущему срезу нельзя приписать суточный темп из более старой пары замеров. Код расчёта теперь сохраняет прогнозы для тех окон, по которым нашлась база. Ранее опубликованные расчёты воспроизводятся с прежними контрольными суммами. [Расчёт](disk_horizon_0226.py) · [Условия приостановки записи](disk-horizon-0226.md)

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime
from latency.audits.disk_horizon_0226 import report
from latency.audits.disk_horizon_0455 import CUTOFFS

r = report(end_ns=1796225050695235000)
cutoff = datetime.fromisoformat(CUTOFFS["sport_5_11"])
days = (cutoff - datetime.fromisoformat(r["observed_utc"])).total_seconds() / 86400
headroom = r["guard_bytes"] - r["allocated_bytes"]
print(r["allocated_bytes"], headroom, round(headroom / days / 1e9, 2), r["unavailable_baselines"])
for row in r["scenarios_at_unchanged_net_growth"]:
    print(row["baseline_hours"], row["projected_guard_utc"], round((row["bytes_per_day"]*days-headroom)/1e9, 2))
PY
```
