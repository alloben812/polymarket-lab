"""Post-hoc C-8 audit variant: three preceding prints within an hour; public trade fields only."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import random
from statistics import median

WEEKS = 90 / 7
SPORTS = (
    "nfl-",
    "cfb-",
    "nba-",
    "cbb-",
    "wnba-",
    "mlb-",
    "nhl-",
    "soccer-",
    "tennis-",
    "mma-",
    "cricket-",
    "golf-",
    "f1-",
    "sports-",
    "esports-",
)


@dataclass
class Event:
    cluster: str
    part: str
    confirmed: bool
    stale_profit: float = 0
    stale_turnover: float = 0
    ceiling: float = 0
    r1: float | None = None
    r1_fill: bool = False


def read_rows(db, cid):
    """Newest-first pages (including ties) become oldest first; discard the opaque sixth field."""
    status = db.execute(
        "SELECT n, done, cursor FROM markets WHERE cid=?", (cid,)
    ).fetchone()
    if not status or not status[1] or status[2]:
        raise ValueError("incomplete market tape")
    rows = []
    for (page,) in db.execute(
        "SELECT data FROM pages WHERE cid=? AND data IS NOT NULL ORDER BY page", (cid,)
    ):
        rows.extend(row[:5] for row in json.loads(gzip.decompress(page)))
    if len(rows) != min(4000, status[0]):
        raise ValueError("incomplete retained tape")
    rows.reverse()
    return rows


def fee_and_delay(market):
    family = market["fam"]
    rate = market.get("feeRate")
    if rate is None:
        if family.startswith(
            SPORTS + ("finance", "tech", "elections", "other")
        ) or family in (
            "crypto-updown-5m-btc",
            "crypto-updown-15m-btc",
        ):
            rate = 0.05
        else:
            rate = 0 if family == "geopolitics" else 0.01
    delay = (
        family.startswith(SPORTS + ("crypto-updown",))
        or family == "finance-updown-short"
    ) and not family.startswith("nba-")
    return float(rate), int(delay)


def resolution(market):
    try:
        values = [float(v) for v in market["op"] or []]
    except (KeyError, TypeError, ValueError):
        return None
    return values[0] if sorted(values) == [0.0, 1.0] else None


def buy_price(row, side):
    _, buy, outcome, price, _ = row
    if buy and outcome == side:
        return price
    if not buy and outcome != side:
        return 1 - price
    return None


def simulate(rows, side, limit, mark, rate):
    spent = pnl = 0.0
    for row in rows:
        price = buy_price(row, side)
        if price is None or not 0 < price <= limit:
            continue
        take = min(row[4] / 2, (50 - spent) / price)
        spent += price * take
        pnl += take * (mark - price - rate * price * (1 - price))
        if spent >= 50 - 1e-9:
            break
    return pnl, spent > 0


def post_price(times, prices, t):
    low, high = bisect_left(times, t + 540), bisect_right(times, t + 660)
    if high - low < 3:
        high = bisect_right(times, t + 600)
        low = max(bisect_left(times, t + 300), high - 3)
    return median(prices[low:high]) if high > low else None


def market_events(market, rows):
    times = [r[0] for r in rows]
    prices = [r[3] if r[2] == 0 else 1 - r[3] for r in rows]
    rate, delay = fee_and_delay(market)
    final = resolution(market)
    next_time = None
    for idx, t in enumerate(times):
        if next_time is not None and t < next_time:
            continue
        end = bisect_left(times, t)
        if end < 3 or times[end - 3] < t - 3600:
            continue
        prev = prices[end - 3 : end]
        level = median(prev)
        diff = prices[idx] - level
        if (
            max(prev) - min(prev) > 0.04
            or not 0.05 <= level <= 0.95
            or abs(diff) < 0.03
        ):
            continue
        sign = 1 if diff > 0 else -1
        jump_time = next(
            (
                times[k]
                for k in range(idx, bisect_right(times, t + 10))
                if sign * (prices[k] - level) >= 0.10
            ),
            None,
        )
        if jump_time is None:
            continue

        next_time = t + 600
        side = int(sign < 0)
        post = post_price(times, prices, t)
        value = final if post is None else post
        confirmed = (
            sign * (post - level) >= 0.10
            if post is not None
            else final == (1 if sign > 0 else 0)
        )
        event = Event(market.get("event") or market["cid"], market["part"], confirmed)
        if value is not None:
            mark = 1 - value if side else value
            arrival = t + 5 + delay
            fills = rows[bisect_left(times, arrival) : bisect_right(times, arrival + 5)]
            if confirmed:
                for row in rows[
                    bisect_left(times, t + 5) : bisect_right(times, t + 600)
                ]:
                    price = buy_price(row, side)
                    if price is not None and price <= mark - 0.02:
                        event.stale_turnover += row[4] * price
                        event.stale_profit += row[4] * (
                            mark - price - rate * price * (1 - price)
                        )
                event.ceiling, _ = simulate(fills, side, mark - 0.02, mark, rate)
            if jump_time <= t + 5:
                seen = prices[idx : bisect_right(times, t + 5)]
                limit = 1 - min(seen) if side else max(seen)
                event.r1, event.r1_fill = simulate(fills, side, limit, mark, rate)
        yield event


def cluster_interval(values):
    if not values:
        return None
    # Same seed, order statistics and number of cluster draws as the published audit.
    rng = random.Random(1)
    draws = sorted(sum(rng.choice(values) for _ in values) for _ in range(2000))
    return [round(draws[100], 1), round(draws[1899], 1)]


def family_summary(mkts, universe, events):
    by_cluster = Counter()
    by_part = Counter()
    filled = set()
    for e in events:
        if e.r1 is not None:
            by_cluster[e.cluster] += e.r1
            by_part[e.part] += e.r1
            if e.r1_fill:
                filled.add(e.cluster)

    totals = {
        "stale_turnover": sum(e.stale_turnover for e in events),
        "stale_profit": sum(e.stale_profit for e in events),
        "ceiling": sum(e.ceiling for e in events),
        "r1": sum(by_cluster.values()),
    }
    volume = sum(m.get("vol") or 0 for m in mkts)
    if (
        round(volume) != universe["sample_volume"]
        or len(mkts) != universe["sample_markets"]
    ):
        raise ValueError("sample volume or count differs from the published family")
    family_volume = universe["volume"]
    scale = family_volume / volume if volume > 0 and family_volume > 0 else None
    metrics = {}
    for key, total in totals.items():
        weekly = total / WEEKS
        metrics[key] = {
            "sample_total": total,
            "sample_per_week": weekly,
            "family_per_week_volume_scaled": weekly * scale
            if scale is not None
            else None,
        }
    ci = cluster_interval(list(by_cluster.values()))
    pnl = totals["r1"]
    share = max(map(abs, by_cluster.values())) / pnl if by_cluster and pnl > 0 else None
    tests = {
        "sample_stale_profit_at_least_25_per_week": totals["stale_profit"] / WEEKS
        >= 25,
        "both_parts_positive_and_ci_positive": bool(
            by_part["early"] > 0 and by_part["late"] > 0 and ci and ci[0] > 0
        ),
        "largest_absolute_cluster_at_most_30pct_and_10_filled": bool(
            share is not None and share <= 0.30 and len(filled) >= 10
        ),
    }
    return {
        "sample_markets": len(mkts),
        "early_markets": sum(m["part"] == "early" for m in mkts),
        "family_markets": universe["markets"],
        "sample_gamma_volume": volume,
        "family_gamma_volume": family_volume,
        "volume_multiplier": scale,
        "events": len(events),
        "confirmed": sum(e.confirmed for e in events),
        "r1_marked_and_triggered": sum(e.r1 is not None for e in events),
        "r1_filled_orders": sum(e.r1_fill for e in events),
        "r1_filled_clusters": len(filled),
        "r1_total_early": by_part["early"],
        "r1_total_late": by_part["late"],
        "r1_total_ci90": ci,
        "r1_largest_absolute_cluster_share": share,
        "weekly_usd": metrics,
        "audit_checks": tests,
        "passes_audit_checks": all(tests.values()),
    }


def table(result):
    lines = [
        "# C-8. Последние три сделки за час",
        "",
        "**Не записано заранее.** Один дополнительный вариант из [проверки от 30 ноября](https://github.com/alloben812/polymarket-lab/blob/1cd6c36/studies/gaps/exchange_sweep_tapes/audit.md). Для оценки исходной цены нужны три последние сделки строго до секунды скачка. Самая старая может предшествовать ему максимум на 3 600 с. Кластером для интервала и доли крупнейшего результата служит событие Gamma, а при отсутствии его имени — рынок. Другие семьи и половины периода считаются отдельно.",
        "",
        "Суммы в таблице указаны в долларах за неделю. Результат по выборке равен сумме за 90 дней, делённой на 90/7. Оценка по семейству умножает её на отношение объёма Gamma всех рынков семейства к объёму отобранных рынков. В выборку входят крупнейшие рынки и до 4 000 последних сделок каждого. Предположение об одинаковом эффекте на единицу объёма на остальных рынках не проверено. У некоторых Up/Down объём Gamma выражен в акциях. В критерий входят только суммы по выборке.",
        "",
        "Оборот и результат тейкеров берутся по подходящим сделкам через 5–600 с после начала скачка. Итоговую цену этих сделок мы узнаём позднее. Верхняя граница для заявки $50 использует будущую цену и сторону. Вариант R1 ждёт подтверждения движения на 10 центов к пятой секунде, учитывает биржевую задержку и получает до половины показанного размера по каждой сделке в следующие пять секунд. Комиссия вычтена. Блоковые метки имеют секундную точность, а доступность заявок в стакане в момент приёма сигнала на Mac здесь не измерена.",
        "",
        "| Семейство | Рынки выборки / всего | События / подтверждены | Оборот выборки | Оборот семейства, оценка | Результат тейкеров выборки | Результат тейкеров семейства, оценка | Верхняя граница $50 выборки | Верхняя граница $50 семейства, оценка | R1 выборки | R1 семейства, оценка | Критерии аудита |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for family, row in result.items():
        cells = [
            family,
            f"{row['sample_markets']} / {row['family_markets']}",
            f"{row['events']} / {row['confirmed']}",
        ]
        for key in ("stale_turnover", "stale_profit", "ceiling", "r1"):
            metric = row["weekly_usd"][key]
            for field in ("sample_per_week", "family_per_week_volume_scaled"):
                value = metric[field]
                cells.append("—" if value is None else f"{value:.2f}")
        if row["early_markets"] in (0, row["sample_markets"]):
            cells.append("отсутствует половина выборки")
        else:
            cells.append("выполнены" if row["passes_audit_checks"] else "не выполнены")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_report(db, sample, universe, destination: Path, checkpoint=None):
    """Run only after the frozen report has succeeded. Publish aggregate JSON and Markdown."""
    families = defaultdict(list)
    for market in sample:
        families[market["fam"]].append(market)
    if set(families) != set(universe["families"]) or len(
        {m["cid"] for m in sample}
    ) != len(sample):
        raise ValueError("family coverage or sample uniqueness mismatch")
    result = {}
    for family in sorted(families):
        events = []
        for market in families[family]:
            if checkpoint:
                checkpoint()
            events.extend(market_events(market, read_rows(db, market["cid"])))
        if checkpoint:
            checkpoint()
        result[family] = family_summary(
            families[family], universe["families"][family], events
        )

    payload = {"pre_registered": False, "variants": 1, "days": 90, "families": result}
    for name, content in (
        (
            "sensitivity.json",
            json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=1) + "\n",
        ),
        ("sensitivity.md", table(result)),
    ):
        path = destination / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(content)
        tmp.replace(path)
    return result
