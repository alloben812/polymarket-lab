"""Refresh October 2026 JOLTS market IDs and check archived first prints against Gamma."""
import json
import re
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

OUT = Path(__file__).resolve().parent / "mapping"
BASE = "https://gamma-api.polymarket.com/events/slug/"
# Table 1, seasonally adjusted, Total, levels in thousands, reference-month (p).
ARCHIVES = {"july": ("09012026", 7271), "august": ("09292026", 7079),
            "september": ("11032026", 7523)}

def markets(month):
    slug = f"jolts-job-openings-{month}-2026"
    req = urllib.request.Request(BASE + slug, headers={"User-Agent": "polymarket-lab/1.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        event = json.load(response)
    rows = []
    for raw in event["markets"]:
        label = raw["groupItemTitle"]
        if not re.fullmatch(r"<\d+\.\d+M|\d+\.\d+M\+|\d+\.\d+M(?:-| to )\d+\.\d+M", label):
            raise ValueError(f"Unexpected JOLTS bracket: {label}")
        values = [int(Decimal(x) * 1000) for x in re.findall(r"(\d+\.\d+)M", label)]
        low = None if label.startswith("<") else values[0]
        high = None if label.endswith("+") else values[-1]
        desc = raw["description"]
        if not all(s in desc for s in ("seasonally adjusted total number of job openings for the total nonfarm sector",
                                        "in thousands of openings", "higher range bracket", "upon release")):
            raise ValueError("JOLTS settlement rules changed")
        outcomes = json.loads(raw["outcomes"])
        if sorted(outcomes) != ["No", "Yes"]:
            raise ValueError("Unexpected outcome labels")
        tokens = dict(zip(outcomes, json.loads(raw["clobTokenIds"]), strict=True))
        if not all(re.fullmatch(r"\d+", t) for t in tokens.values()) or len(set(tokens.values())) != 2:
            raise ValueError("Unexpected token IDs")
        row = dict(slug=raw["slug"], market_id=raw["id"], condition_id=raw["conditionId"],
                   question=raw["question"], label=label, description=desc,
                   lower=low, upper=high, lower_inclusive=low is not None, upper_inclusive=False,
                   yes_token=tokens["Yes"], no_token=tokens["No"])
        if month in ARCHIVES:
            if not raw["closed"] or raw["umaResolutionStatus"] != "resolved":
                raise ValueError(f"Unresolved historical market {raw['id']}")
            row["resolved_prices"] = dict(zip(outcomes, json.loads(raw["outcomePrices"]), strict=True))
        elif raw["closed"] or not raw["acceptingOrders"]:
            raise ValueError(f"October snapshot has a closed market {raw['id']}")
        rows.append(row)
    rows.sort(key=lambda x: (x["lower"] is not None, x["lower"]))
    if not rows or rows[0]["lower"] is not None or rows[-1]["upper"] is not None:
        raise ValueError("Missing JOLTS tails")
    for previous, following in zip(rows, rows[1:]):
        if previous["upper"] != following["lower"]:
            raise ValueError("Gap or overlap in JOLTS brackets")
    return dict(slug=slug, event_id=event["id"], url=BASE+slug, title=event["title"],
                series="JTS000000000000000JOL", unit="thousands_of_openings",
                vintage="first monthly release; use the current-month preliminary observation",
                adjustment="seasonally adjusted", markets=rows)

def main():
    current = markets("october")
    history = []
    for month, (date, value) in ARCHIVES.items():
        e = markets(month)
        chosen, = [m for m in e["markets"] if (m["lower"] is None or m["lower"] <= value)
                   and (m["upper"] is None or value < m["upper"])]
        winner, = [m for m in e["markets"] if m["resolved_prices"] == {"Yes": "1", "No": "0"}]
        settled = all(m["resolved_prices"] in ({"Yes": "1", "No": "0"}, {"Yes": "0", "No": "1"}) for m in e["markets"])
        history.append(dict(reference_month=month, archive=f"https://www.bls.gov/news.release/archives/jolts_{date}.htm",
                            value=value, predicted_market_id=chosen["market_id"], winner_market_id=winner["market_id"],
                            winner_label=winner["label"], match=settled and chosen["market_id"] == winner["market_id"],
                            event=e))
    data = dict(release="jolts", release_at_utc="2026-12-01T15:00:00Z", reference_period="2026-10",
                inspected_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"), events=[current],history=history,
                fallback="If delayed, wait until the scheduled time of the next JOLTS release; only then use the most recent earlier month available.",
                rounding="Use the published integer thousands in Table 1, Total, latest reference month. Never round the headline in millions.",
                discovery=dict(search=["JOLTS","job openings","job vacancies"], unique_applicable_open_events=1))
    related_slug = "tech-layoffs-up-or-down-in-2026"
    req = urllib.request.Request(BASE + related_slug, headers={"User-Agent": "polymarket-lab/1.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        annual = json.load(response)
    raw, = annual["markets"]
    tokens = dict(zip(json.loads(raw["outcomes"]), json.loads(raw["clobTokenIds"]), strict=True))
    if set(tokens) != {"Up", "Down"}:
        raise ValueError("Changed annual layoffs contract")
    data["related_events"] = [dict(slug=related_slug, event_id=annual["id"],
        series="JTU5100LDL", url=BASE+related_slug, mapping_policy="reference_only",
        reason="Annual sum of monthly NSA information-sector layoffs. A single October JOLTS openings print cannot select an outcome.",
        markets=[dict(slug=raw["slug"], market_id=raw["id"], condition_id=raw["conditionId"],
                      question=raw["question"], description=raw["description"], tokens=tokens,
                      unit="thousands_of_people", threshold=447, equal="50-50")])]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"jolts.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    md = ["# Вакансии США, 1 декабря 2026, 15:00 UTC", "",
          "Октябрь, США, все несельскохозяйственные отрасли. Берём первую оценку из таблицы 1 JOLTS, строка Total, число вакансий на последний рабочий день месяца с сезонной поправкой. Единица таблицы и границ ниже — тысяча вакансий. Используется точность опубликованной таблицы. Например, 7 079 тыс. в тексте округлены до 7,1 млн; расчёт по заголовку выбрал бы другую корзину. При общем пороге выигрывает верхняя корзина. При переносе ждём до назначенного часа следующей публикации JOLTS, после чего правила разрешают использовать последний доступный предшествующий месяц. " + f"[Правила восьми рынков]({current['url']})", "",
          "| Интервал, тыс. | ID рынка | Yes-токен | No-токен |","|---|---|---|---|"]
    for row in current["markets"]:
        lo, hi = row["lower"], row["upper"]
        band = f"x < {hi}" if lo is None else (f"x ≥ {lo}" if hi is None else f"{lo} ≤ x < {hi}")
        md.append(f"| {band} | {row['market_id']} | {row['yes_token']} | {row['no_token']} |")
    md += ["", "## Проверка по первым публикациям", "",
           "| Месяц | Тысяч вакансий | Предсказанная корзина = победитель Gamma | Источники |","|---|---:|---|---|"]
    for h in history:
        md.append(f"| {h['reference_month']} | {h['value']} | {h['winner_label']} · {h['match']} · ID {h['winner_market_id']} | [BLS]({h['archive']}) · [расчёт]({h['event']['url']}) |")
    md += ["","Проверка использует собственные границы каждого исторического месяца и окончательные цены обеих сторон. Исходные тексты, condition ID и токены каждой корзины есть в [jolts.json](jolts.json).",
           "", "Воспроизведение из корня проекта: `python3 -I latency/jolts.py`. Команда обновляет снимок открытых рынков. После закрытия рынка она останавливается до записи.", ""]
    md += ["## Связанный годовой рынок", "",
           "Октябрьский отчёт также содержит компоненту годовой суммы увольнений в отрасли Information без сезонной поправки. Правила задают FRED JTU5100LDL: сумма 2026 года выше 447 тыс. даёт Up, ниже — Down, при равенстве выплата 50:50. Срок ожидания данных — 30 июня 2027 года по ET. По одному числу вакансий исход определить нельзя. Оба токена хранятся отдельно в JSON. "
           + f"[Правила рынка {raw['id']}]({BASE + related_slug})", ""]
    (OUT/"jolts.md").write_text("\n".join(md))
    matched = sum(item["match"] for item in history)
    print(f"{len(current['markets'])} current buckets; {matched}/{len(history)} historical matches")
    if matched != len(history):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
