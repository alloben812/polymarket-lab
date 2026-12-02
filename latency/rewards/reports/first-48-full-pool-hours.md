# Первые 48 полных часов наблюдения за 855 рынками наград

С **30 ноября 21:00 до 2 декабря 21:00 UTC** на 855 рынках было возможно 2 462 400 наблюдений по одной минуте на рынок. К 30-й секунде измерить конкуренцию в полосе наград удалось в **1 713 534 случаях (69,59%)**. По фактически пришедшей в течение минуты паре стаканов — в **2 041 489 (82,91%)**. Список рынков зафиксировали 30 ноября в 22:45, поэтому первые 105 минут оценены с ретроспективным отбором. [Определения и состав списка](../hourly_pool_share.md)

### Измеренные доли

В основном режиме котировки выбраны по книге предыдущей минуты, а оцениваются по книге текущей минуты, полученной к секунде 30. Дополнительный режим выбирает и оценивает котировки по одной фактически полученной книге. «Пустая полоса» означает нулевой балл конкурентов. Две другие строки каждого режима показывают среднюю модельную долю собственного балла при постановке минимального размера. Денежные выплаты и исполнение заявок этот расчёт не измеряет.

| Момент оценки | Что измерено | Пригодных рынко-минут | Среднее по рынко-минутам | Среднее с весом по ставке | Сумма весов по ставке¹ |
|---|---|---:|---:|---:|---:|
| К секунде 30 | Пустая полоса | 1 713 534 | 10,284% | 4,266% | 158 219 596,67 |
| К секунде 30 | Котировка по лучшей цене | 1 543 396 | 6,266% | 3,880% | 151 757 565,06 |
| К секунде 30 | Котировка на половине ширины полосы | 1 590 915 | 13,030% | 5,548% | 151 862 553,88 |
| По полученной книге | Пустая полоса | 2 041 489 | 10,942% | 4,427% | 183 902 488,02 |
| По полученной книге | Котировка по лучшей цене | 1 828 372 | 6,598% | 4,056% | 176 202 241,10 |
| По полученной книге | Котировка на половине ширины полосы | 1 894 866 | 14,067% | 5,926% | 176 450 119,85 |

¹ Вес одной пригодной рыночной минуты равен наблюдаемой суточной ставке награды её рынка. Таблица складывает эти веса за каждую минуту. Пустых полос обнаружено **176 218** к секунде 30 и **223 384** по полученной книге. Для лучших цен и половины полосы CSV публикует доли при известных оценках, включая измеренный ноль. Абсолютные собственные и чужие баллы, число ненулевых баллов и уникальные рынки за весь период по этим почасовым строкам восстановить нельзя. [Поля почасовой строки](../hourly_pool_share.py)

### Где пропали наблюдения

Запись есть в **2 860 из 2 880 минут**. В часах 1 декабря с 14:00 и с 15:00 отсутствует по десять минут, вместе это 17 100 рынко-минут. Оба списка наград дошли до конца в **2 813 минутах**. В 47 записанных минутах хотя бы один список остался неполным. В **28 из 48** часов оба списка прочитаны во всех 60 минутах. Полный обход книг по всей площадке регистратор отметил только в двух минутах. Даже без полного обхода отдельные пары из фиксированных 855 рынков оставались пригодными.

| Причина отсутствия оценки конкуренции | К секунде 30 | По полученной книге |
|---|---:|---:|
| Нет записи минуты | 17 100 | 17 100 |
| Рынок отсутствует в двух полностью прочитанных списках | 352 816 | 352 816 |
| Списки неполные, наличие рынка неизвестно | 11 312 | 11 312 |
| Нет известной конфигурации к сроку / конфликт конфигураций | 3 619 / 406 | 0 / 409 |
| Нет пригодной пары стаканов | 36 489 | 39 274 |
| Пара получена позже срока | 314 736 | 0 |
| Нет предыдущей котировки / изменились её параметры | 11 928 / 460 | 0 / 0 |
| **Всего** | **748 866** | **420 911** |

Дополнительный режим дал на 327 955 больше пригодных оценок конкуренции. Эта разность учитывает и другие различия режимов, включая срок определения конфигурации и требование предыдущей котировки. По одним почасовым итогам нельзя сопоставить каждый пропущенный случай с позднее появившейся парой.

### Первые и вторые сутки

Граница двух 24-часовых частей — 1 декабря в 21:00 UTC. Во вторые сутки записаны все 1 440 минут, а оба списка полностью прочитаны в 1 428 случаях против 1 385 за первые сутки. При этом число рынко-минут, когда рынок отсутствовал в полных списках, выросло с **93 717 до 259 099**.

| 24 часа | Метод | Измерена конкуренция | Пустая полоса | Лучшая цена | Половина полосы |
|---|---|---:|---:|---:|---:|
| Первые | К секунде 30 | 904 145 | 11,230% | 6,267% | 14,026% |
| Вторые | К секунде 30 | 809 389 | 9,227% | 6,264% | 11,905% |
| Первые | По полученной книге | 1 084 796 | 11,695% | 6,572% | 14,869% |
| Вторые | По полученной книге | 956 693 | 10,089% | 6,627% | 13,146% |

### Воспроизведение

Команда из корня проекта читает только 96 почасовых строк двух режимов. Частичные 15 минут до окна исключены. Каждая строка получает вес, равный собственному знаменателю выбранного показателя. Для взвешенной доли используется напечатанная сумма наблюдаемых ставок. Точность результата ограничена десятичным представлением средних в CSV. SHA-256 заголовка и выбранных строк — `c07f438c90143e3194318c2a64d7d511483d07a7425a7c77dfa1fb83baf3298c`. SHA-256 полного вывода — `85ec1d4d7b5fe44f911415e597721dc2330487c0f4224de11a8ddc411e299678`.

```sh
python3 - <<'PY'
import csv, io, json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

source = Path("latency/data/rewards/hourly_pool_share/hourly.csv")
start = datetime(2026, 11, 30, 21, tzinfo=timezone.utc)
hours = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00Z") for i in range(48)]
modes = ("by_30s", "observed")
with source.open(newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = [r for r in reader if r["hour_utc"] in hours]
order = [(hour, mode) for hour in hours for mode in modes]
assert [(r["hour_utc"], r["mode"]) for r in rows] == order
assert all(r["cohort_markets"] == "855" and r["window_state"] == "full_hour" and
           r["elapsed_minutes"] == "60" and r["market_minutes"] == "51300" for r in rows)
raw = io.StringIO()
writer = csv.DictWriter(raw, fields, lineterminator="\n")
writer.writeheader()
writer.writerows(rows)
source_hash = sha256(raw.getvalue().encode()).hexdigest()
assert source_hash == "c07f438c90143e3194318c2a64d7d511483d07a7425a7c77dfa1fb83baf3298c"
shared = ("elapsed_minutes","recorded_minutes","full_listing_minutes","complete_book_minutes",
          "market_minutes","unrecorded_market_minutes")
for a,b in zip(rows[::2],rows[1::2]):
    assert all(a[k] == b[k] for k in shared)
exclusions = ("absent_closed_lists","list_unknown","no_config","config_conflict","no_pool",
              "invalid_parameters","missing_or_invalid_pair","no_preceding_quote",
              "sample_after_cutoff","parameters_changed")
def aggregate(group):
    counts = {k:sum(int(r[k]) for r in group) for k in (*shared,*exclusions,"observed")}
    assert counts["market_minutes"] == counts["unrecorded_market_minutes"] + counts["observed"] + sum(counts[k] for k in exclusions)
    out = {}
    for metric in ("empty","best","half"):
        n = sum(int(r[metric+"_n"]) for r in group)
        denominator = sum(D(r[metric+"_rate_denominator"]) for r in group)
        sums = [D(r[metric+"_share"])*D(r[metric+"_n"]) for r in group if int(r[metric+"_n"])]
        s = sum(sums)
        weighted = sum(D(r[metric+"_rate_weighted"])*D(r[metric+"_rate_denominator"]) for r in group if D(r[metric+"_rate_denominator"]))
        out[metric] = dict(n=n, pct=f"{100*s/n:.6f}", rate_den=f"{denominator:.6f}",
                           rate_pct=f"{100*weighted/denominator:.6f}", count_missing=counts["market_minutes"]-n)
        if metric == "empty":
            assert all(abs(x - round(x)) < D("1e-8") for x in sums)
            out[metric]["empty_count"] = sum(round(x) for x in sums)
    return dict(counts=counts, metrics=out)
common = rows[::2]
result = {"source_rows_sha256":source_hash,
          "hours_with_both_lists_in_all_60_minutes":sum(r["full_listing_minutes"]=="60" for r in common),
          "hours_with_missing_files":{r["hour_utc"]:60-int(r["recorded_minutes"]) for r in common if r["recorded_minutes"]!="60"}}
for title,blocks in (("48h",rows),("first_24h",rows[:48]),("last_24h",rows[48:])):
    result[title] = {mode:aggregate([r for r in blocks if r["mode"]==mode]) for mode in modes}
print(json.dumps(result, sort_keys=True, indent=2))
PY
```
