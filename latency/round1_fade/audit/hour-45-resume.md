# Возобновление обработки 45-го футбольного часа

1 декабря в 19:04:05 UTC программа остановилась на 45-м часе, 27 октября 13:00 UTC. Центральный манифест уже был сохранён. Следующим по порядку требовался манифест за 12:00. Его размер в каталоге закреплённой версии архива — 6 384 355 байт, а местный предел одного ответа — 4 000 000 байт. Счётчик перед остановкой показывал 44 завершённых часа, 0 частичных и 0 пропущенных.

Программа теперь получает такой манифест двумя запросами. Для первого диапазона нужны 4 000 000 байт, для второго — 2 384 355. После проверки обоих диапазонов она сверяет собранный файл с Git-объектом архива `1e50dc64d504dc5178e64ed68209ecd9338c4fe6`. При повторной ошибке в статусе будет виден час запрашиваемого файла. [Исправление и проверки](https://github.com/alloben812/polymarket-lab/commit/7e2427c2cbf75f2f5b46bdd7c1c1ddd3e3cd7dc1)

Ниже команда проверяет по опубликованным хешам первые 43 и 44 часовые квитанции. Затем она сравнивает результаты двух независимых чтений трёх архивных манифестов. Для повтора на Mac нужны локальные квитанции обоих исследований.

```sh
latency/.venv/bin/python - <<'PY'
import hashlib
import json
import sqlite3
from pathlib import Path
from latency.round1_fade.audit.hours_21_23 import audit

result = audit(previous=43, previous_sha="2ee9662af17c33ba4174e50b8c402e8cb48723881e2f0d9ab6f14aea60355061",
               through=44, through_sha="e4330d0a3b684bc420fdf53f10d7d41ac5a0c1c49b3bc290810208bfe8fd4648")
primary = result["primary"]["out_of_sample"]["cumulative"]
print(primary["fills"], primary["matches_with_fills"], round(primary["v_hold"], 2), round(primary["v_exit10"], 2))
base = Path("latency/data")
db = sqlite3.connect((base / "book_gate/part-b/coverage.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
for slot in ("12", "13", "14"):
    hour = "2026-10-27T" + slot
    state, sha, raw = db.execute("SELECT status,digest,doc FROM ranked WHERE hour=?", (hour,)).fetchone()
    assert state == "ok" and hashlib.sha256(raw.encode()).hexdigest() == sha
    football = json.loads((base / "round1_fade/manifests" / (hour + ".json")).read_bytes())
    other = json.loads(raw)
    assert football["archive_revision"] == other["revision"]
    assert football["manifest_sha256"] == other["proof"]["manifest_sha256"]
    print(hour, football["manifest_sha256"])
db.close()
PY
```

Вывод на Mac 1 декабря:

```text
62 36 -486.99 -656.88
2026-10-27T12 26fd51556a5ea0c138500e2affc171d55e4dd4acdf3d823b1b7d33e3c996f2f8
2026-10-27T13 85c962cc53a4f291beceaa00ccb89bf6e1921c223877d87b464a0a2d678db79d
2026-10-27T14 f48dab09902e326440f8e59cba32db1a6dbd105f7c83fd818a36cd96df5b9d9e
```

В 19:11:37 UTC программа перешла к сделкам из `2026-10-27T13.sports.parquet`. В 19:13:17 команда `latency/.venv/bin/python -m latency.round1_fade.service status` показала `stage=selecting_prints`, `source_hour=2026-10-27T12`, `row_group=7`, `groups_total=36`, `processed_hours=44`, `partial_hours=0`, `skipped_hours=0`. Оба файла относятся к обработке 45-го зарегистрированного часа.

На 44-м часе модель совершила четыре покупки в двух матчах. Три купленных исхода выиграли. За этот час после комиссий получились +$42,88 при удержании до расчёта и −$21,17 при попытке выхода через десять минут. За все 44 часа в контрольной выборке вне обучения получились 62 покупки в 36 матчах, соответственно −$486,99 и −$656,88. По протоколу до оценки стратегии требуется минимум 300 часов.
