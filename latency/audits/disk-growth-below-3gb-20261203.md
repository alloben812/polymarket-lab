# Суточный темп роста диска опустился ниже 3 ГБ

**3 декабря, 23:23 UTC. Суточный темп роста данных впервые опустился ниже 3 ГБ за всё время сопоставимых замеров.** В 23:08 он составлял 3,139 ГБ за 24 часа, а в 23:23 — 2,826 ГБ. За 14 мин 54 с между замерами занятое место выросло на 122 880 байт. Снизился темп за счёт сдвига начала суточного интервала. Всего занято **48,559 ГБ** при пороге остановки записи 48,5 ГБ и квоте 50 ГБ. Стаканы и лента сделок по-прежнему на паузе. [Предыдущий замер за полные сутки и правила измерения](disk-third-day-20261203.md).

Проверка на Mac из корня проекта читает два соседних измерения в хронологическом порядке. Для каждого она выводит занятые байты, время его исходного замера за предыдущие сутки и нормированный прирост в байтах за 24 часа.

```sh
latency/.venv/bin/python - <<'PY'
import sqlite3
from latency.disk_usage import assessment

with sqlite3.connect("file:latency/data/disk-observations.sqlite?mode=ro", uri=True) as db:
    db.row_factory = sqlite3.Row
    rows = db.execute("SELECT * FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns",
                      (1796339333171864000, 1796340227422721000)).fetchall()
    assert len(rows) == 2
    for row in rows:
        result = assessment(db, row)
        window = result["daily_comparison"]
        print(result["allocated_bytes"], window["from_utc"], window["net_change_bytes_per_24h"])
PY
```

Вывод двух строк — `48559222784 2026-12-02T22:56:14.393+00:00 3139119010` и `48559345664 2026-12-02T23:11:17.589+00:00 2825889764`.
