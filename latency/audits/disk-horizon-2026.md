# Запас места к концу вторых спортивных суток, 2 декабря в 20:26 UTC

Шестичасовой прогноз впервые с 13:11 UTC дал положительный запас **63,144 секунды**, или **13 094 352 байта**, к спортивной отсечке 3 декабря в 03:14:01.531592 UTC. Переход виден только в последнем сохранённом замере. В предыдущих двух расчётах при шестичасовом темпе не хватало 813 725 284 байт в 19:53 и 353 645 608 байт в 20:09. Между положительными замерами 13:11 и 20:26 было 25 отрицательных и один без подходящей базы.

В 20:26:09.582 UTC в `latency/data` учтены 43 412 115 456 байт. До защитного порога 48 500 000 000 байт оставалось 5 087 884 544. Чтобы оставаться ниже порога до спортивной отсечки, чистый прирост должен в среднем укладываться в 17 963 147 275 байт/сутки на оставшиеся 6 ч 47 мин 52 с.

| Интервал для оценки темпа | Байты в сутки | Прогноз достижения порога 3 декабря, UTC | Запас к спортивной отсечке, с | Запас к спортивной отсечке, байты |
|---|---:|---:|---:|---:|
| 6 ч | 17 916 916 710 | 03:15:04.675 | +63,144 | +13 094 352 |
| 12 ч | 18 507 802 753 | 03:02:01.360 | −720,171 | −154 268 300 |
| 24 ч | 18 040 662 872 | 03:12:16.382 | −105,149 | −21 955 529 |

Каждая оценка линейно продолжает измеренное изменение занятого места. Отрицательный запас означает, что при таком темпе регистратор достигнет своего порога до окончания записи вторых суток. Команда из корня репозитория проверяет все замеры от 13:11 до фиксированной отсечки 20:26. Для начала каждого окна она берёт ближайший замер не позднее расчётного начала с допуском 30 минут. [Порог регистраторов](../disk_policy.py) · [Спортивная отсечка](disk_horizon_0455.py)

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from contextlib import closing
from datetime import datetime
from fractions import Fraction
import sqlite3

from latency.audits.disk_horizon_0455 import CUTOFFS
from latency.disk_policy import RECORDER_STOP
from latency.disk_usage import DAY, TOLERANCE, iso
from latency.run import DATA

first, last = 1796217072864845000, 1796243169582558000
deadline = datetime.fromisoformat(CUTOFFS["sport_5_11"])
cut = int(deadline.timestamp()) * 10**9 + deadline.microsecond * 1000
uri = (DATA / "disk-observations.sqlite").as_uri() + "?mode=ro"
with closing(sqlite3.connect(uri, uri=True)) as db:
    data = db.execute("SELECT ns,allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns", (first, last)).fetchall()
    middle = Counter()
    for t, used in data:
        for h in ((6, 12, 24) if t == last else (6,)):
            target = t - DAY * h // 24
            ref = db.execute("SELECT ns,allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns DESC LIMIT 1", (target - TOLERANCE, target)).fetchone()
            if ref is None:
                if first < t < last:
                    middle["missing"] += 1
                continue
            speed = Fraction(used - ref[1], t - ref[0])
            assert speed > 0
            free = RECORDER_STOP - used
            guard = t + int(free / speed)
            margin = free - speed * (cut - t)
            if first < t < last:
                middle["after" if margin > 0 else "before"] += 1
            if t == first or t >= data[-3][0]:
                print(iso(t), h, iso(guard), f"{(guard-cut)/1e9:+.3f}", round(margin), round(speed*DAY))
    print("intervening", dict(middle))
    print("used, headroom, required maximum bytes/day", used, free, round(Fraction(free * DAY, cut - last)))
PY
```
