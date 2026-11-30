"""Offline C-12 map of static two-sided quotes; records are indexed by UTC epoch minute."""

import argparse
from array import array
from collections import Counter, defaultdict
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from statistics import median
import time

from pmlab.gamma import family as broad_family
from latency.rewards import families
from .capture import ROOT, records
from .formula import evaluate
from .trades import counts, slot_path

REPORTS = Path(__file__).resolve().parent / "reports"
PROTOCOL = "5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb"


def iso(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%Y-%m-%d %H:%M UTC")


def classify(meta):
    if not meta:
        return "unknown-metadata"
    if "ornn" in (meta.get("question") or "").lower():
        return "ornn-gpu"
    tags = meta.get("tags") or []
    broad = broad_family({**meta, "tags": [{"slug": tag} for tag in tags]})
    if not tags and not meta.get("sportsMarketType"):
        # Native-only Gamma fallback and first captures may be missing classification data.
        return "unknown-metadata"
    return families.raw_family({**meta, "family": broad})


def multi_rate(row, tick):
    day = datetime.fromtimestamp(tick * 60, UTC).date().isoformat()
    return sum(
        float(item["rate_per_day"])
        for item in row["rewards_config"]
        if str(item["start_date"])[:10] <= day <= str(item["end_date"])[:10]
    )


def snapshot(path, tick):
    configs, metadata, books = {}, {}, defaultdict(dict)
    received, multi = {}, {}
    end = None
    conflicts = set()

    def put_config(target, cid, item):
        signature = ("total_daily_rate", "rewards_min_size", "rewards_max_spread")
        if cid in target and any(
            float(item[k]) != float(target[cid][k]) for k in signature
        ):
            conflicts.add(cid)
        target[cid] = item

    with records(path) as rows:
        for row in rows:
            kind = row["type"]
            if kind == "current":
                for conf in row["configs"]:
                    put_config(configs, conf["condition_id"], conf)
            elif kind == "multi":
                for raw in row["markets"]:
                    cid = raw["condition_id"]
                    rate = multi_rate(raw, tick)
                    put_config(
                        multi,
                        cid,
                        dict(
                            condition_id=cid,
                            total_daily_rate=rate,
                            source="multi",
                            rewards_min_size=raw["rewards_min_size"],
                            rewards_max_spread=raw["rewards_max_spread"],
                        ),
                    )
                    if cid not in metadata:
                        metadata[cid] = dict(
                            slug=raw.get("market_slug"),
                            question=raw.get("question"),
                            tokens=[v["token_id"] for v in raw["tokens"]],
                            outcomes=[v["outcome"] for v in raw["tokens"]],
                        )
            elif kind in ("gamma", "fallback"):
                for m in row["markets"]:
                    cid = m["conditionId"]
                    metadata[cid] = {**metadata.get(cid, {}), **m}
            elif kind == "books":
                for b in row["books"]:
                    cid = b["market"]
                    if (
                        float(
                            (multi.get(cid) or configs.get(cid, {})).get(
                                "total_daily_rate", 0
                            )
                        )
                        >= 20
                    ):
                        books[cid][b["asset_id"]] = b
                        received[cid] = row["received_ms"]
            elif kind == "end":
                end = row
    if not end or end["minute"] != tick:
        raise ValueError("unsealed_or_wrong_minute")
    # /multi rates are reconstructed for the observed UTC date. /current supplies
    # the separately labelled fallback when /multi was unavailable for a market.
    configs.update(multi)
    for cid in conflicts:
        configs.pop(cid, None)
    end["conflicting_config_ids"] = len(conflicts)
    return configs, metadata, books, received, end


class Market:
    def __init__(self):
        self.slug = None
        self.family = "unknown-metadata"
        self.seen = self.valid = self.inside = self.affordable_valid = 0
        self.params = Counter()
        self.sources = Counter()
        self.invalid = Counter()
        self.competitors = array("d")
        self.depths = array("d")
        self.all_ratios = array("d")
        self.ratios = array("d")
        self.first_capital = {}
        self.accrued = Counter()
        self.reward_per_dollar = self.shares = self.sensitivity = 0.0
        self.eligible_capital = array("d")
        self.timing = array("d")

    def observe(self, conf, meta, pair, received, tick):
        rate, size, band = (
            float(conf[k])
            for k in ("total_daily_rate", "rewards_min_size", "rewards_max_spread")
        )
        self.sources[conf.get("source", "current")] += 1
        self.params[(rate, size, band)] += 1
        self.seen += 1
        if not meta:
            self.invalid["missing_metadata"] += 1
            return
        self.slug = meta.get("slug") or self.slug
        family = classify(meta)
        if family != "unknown-metadata":
            self.family = family
        if (
            meta.get("closed")
            or meta.get("acceptingOrders") is False
            or meta.get("enableOrderBook") is False
        ):
            self.invalid["market_closed"] += 1
            return
        tokens = list(meta["tokens"])
        names = [str(n).casefold() for n in meta["outcomes"]]
        if names == ["no", "yes"]:
            tokens.reverse()
        if len(tokens) != 2 or any(t not in pair for t in tokens):
            self.invalid["missing_pair"] += 1
            return
        try:
            value = evaluate(pair[tokens[0]], pair[tokens[1]], size, band)
        except (ValueError, KeyError) as error:
            self.invalid[str(error)] += 1
            return
        self.valid += 1
        self.inside += int(value["inside"])
        self.competitors.append(value["competitor"])
        self.depths.append(value["band_depth_usd"])
        if value["band_depth_usd"] > 0:
            self.ratios.append(rate / value["band_depth_usd"])
        if value["all_depth_usd"] > 0:
            self.all_ratios.append(rate / value["all_depth_usd"])
        self.timing.append(received / 1000 - tick * 60)
        day = tick // 1440
        first = self.first_capital.setdefault(day, value["capital"])
        if first > 200 or value["capital"] > 200:
            return
        self.affordable_valid += 1
        self.eligible_capital.append(value["capital"])
        self.shares += value["share"]
        self.sensitivity += value["one_maker_share"]
        income = rate * value["share"]
        self.accrued[day] += income / 1440
        self.reward_per_dollar += income / value["capital"]

    def result(self, cid, ticks, prints, trade_minutes):
        n = self.affordable_valid
        return dict(
            condition_id=cid,
            slug=self.slug,
            family=self.family,
            rate_minimum_band_cents=[
                dict(rate=r, minimum=s, band_cents=v, minutes=m)
                for (r, s, v), m in sorted(self.params.items())
            ],
            seen=self.seen,
            valid=self.valid,
            in_band=self.inside,
            affordable_valid=n,
            invalid_minutes=dict(self.invalid),
            rate_source_minutes=dict(self.sources),
            first_valid_collateral_usd=self.first_capital,
            median_competitor_score=mid(self.competitors),
            median_qualifying_depth_usd=mid(self.depths),
            median_rate_over_all_depth=mid(self.all_ratios),
            median_rate_over_qualifying_depth=mid(self.ratios),
            positive_depth_minutes=len(self.ratios),
            median_collateral_usd=mid(self.eligible_capital),
            median_receipt_offset_s=mid(self.timing),
            share_on_affordable_valid_minutes=self.shares / n if n else None,
            one_competitor_share_on_affordable_valid_minutes=self.sensitivity / n
            if n
            else None,
            snapshot_reward_usd_by_partial_utc_day=dict(self.accrued),
            gross_usd_per_day_on_valid_minutes=sum(self.accrued.values()) * 1440 / n
            if n
            else None,
            gross_usd_per_day_over_window=sum(self.accrued.values()) * 1440 / ticks
            if n
            else None,
            gross_daily_per_collateral_dollar_over_window=self.reward_per_dollar / ticks
            if n
            else None,
            public_trades_observed=prints.get(cid, 0) if trade_minutes else None,
        )


def mid(values):
    return median(values) if values else None


def describe(values):
    values = sorted(value for value in values if value is not None)
    return dict(
        n=len(values),
        median=mid(values),
        p10=values[(len(values) - 1) // 10] if values else None,
        p90=values[(len(values) - 1) * 9 // 10] if values else None,
    )


def calculate(root, start, stop):
    markets = defaultdict(Market)
    pools, universe = defaultdict(list), []
    invalid, reasons = [], Counter()
    closed_count = 0
    digest = hashlib.sha256()
    for tick in range(start, stop):
        path = root / "minutes" / f"{tick}.jsonl.zst"
        if not path.exists():
            invalid.append(tick)
            reasons["missing_file"] += 1
            continue
        try:
            configs, metadata, books, times, end = snapshot(path, tick)
        except ValueError as exc:
            invalid.append(tick)
            reasons[str(exc)] += 1
            continue
        with path.open("rb") as source:
            digest.update(
                f"{tick}:".encode() + hashlib.file_digest(source, "sha256").digest()
            )
        if end["universe_closed"]:
            sums = Counter()
            for cid, conf in configs.items():
                rate = float(conf["total_daily_rate"])
                if rate > 0:
                    sums[classify(metadata.get(cid))] += rate
            # Fill observed absences with zero; missing census minutes do not enter the median.
            for f in sums.keys() - pools.keys():
                pools[f] = [0.0] * closed_count
            for f in pools:
                pools[f].append(sums[f])
            closed_count += 1
        universe.append(
            dict(
                minute=tick,
                active=end["eligible"],
                observed_total_daily_pool=sum(sums.values())
                if end["universe_closed"]
                else None,
                both_books=end["both_books"],
                universe_closed=end["universe_closed"],
                duplicate_current=end["repeated_ids"],
                duplicate_multi=end.get("multi_repeated_ids"),
                conflicting_config_ids=end["conflicting_config_ids"],
                multi_closed=end.get("multi_closed"),
                complete_books=end.get(
                    "books_complete",
                    bool(
                        end["universe_closed"] and end["both_books"] == end["eligible"]
                    ),
                ),
            )
        )
        for cid, conf in configs.items():
            if float(conf["total_daily_rate"]) >= 20:
                markets[cid].observe(
                    conf, metadata.get(cid), books.get(cid, {}), times.get(cid), tick
                )
    prints, trade_minutes = counts(root, start, stop)
    trade_digest = hashlib.sha256()
    for tick in sorted(trade_minutes):
        with slot_path(root, tick).open("rb") as source:
            trade_digest.update(
                f"{tick}:".encode() + hashlib.file_digest(source, "sha256").digest()
            )
    ticks = stop - start
    results = [
        m.result(cid, ticks, prints, trade_minutes)
        for cid, m in sorted(markets.items())
    ]
    grouped = defaultdict(list)
    for m in results:
        grouped[m["family"]].append(m)
    families_out = {}
    for f in sorted(pools.keys() | grouped.keys()):
        family_markets = grouped[f]
        families_out[f] = dict(
            median_total_pool_usd_day=mid(pools.get(f, [])),
            markets_R20=len(family_markets),
            rate_over_all_depth=describe(
                m["median_rate_over_all_depth"] for m in family_markets
            ),
            rate_over_depth=describe(
                m["median_rate_over_qualifying_depth"] for m in family_markets
            ),
            daily_per_dollar=describe(
                m["gross_daily_per_collateral_dollar_over_window"]
                for m in family_markets
            ),
        )
    rankable = [
        m
        for m in results
        if m["gross_daily_per_collateral_dollar_over_window"] is not None
    ]
    ranked = sorted(
        rankable,
        key=lambda m: (
            -m["gross_daily_per_collateral_dollar_over_window"],
            m["condition_id"],
        ),
    )
    return dict(
        protocol_sha256=PROTOCOL,
        start=start,
        end_exclusive=stop,
        closed_universe_minutes=closed_count,
        median_total_daily_pool_usd=mid(
            [r["observed_total_daily_pool"] for r in universe if r["universe_closed"]]
        ),
        skipped_minutes=invalid,
        skipped_reasons=dict(reasons),
        book_inputs_sha256=digest.hexdigest(),
        trade_inputs_sha256=trade_digest.hexdigest(),
        coverage=universe,
        complete_public_trade_minutes=len(trade_minutes),
        missing_trade_minutes=sorted(set(range(start, stop)) - trade_minutes),
        families=families_out,
        markets=results,
        top20=[m["condition_id"] for m in ranked[:20]],
    )


def fmt(value):
    return "—" if value is None else f"{value:.4g}"


def render(data):
    rows = {m["condition_id"]: m for m in data["markets"]}
    start, stop = data["start"], data["end_exclusive"]
    coverage = data["coverage"]
    all_counts = describe(r["active"] for r in coverage if r["universe_closed"])
    lines = [
        "# C-12. Награда за минимальную пару заявок",
        "",
        f"Промежуток с {iso(start)} до {iso(stop)}. За {stop - start} минут получено {data['closed_universe_minutes']} обходов списка до конечной страницы. "
        f"Медиана числа активных пулов — {fmt(all_counts['median'])}. "
        f"Медиана суммы наблюдавшихся дневных пулов — {fmt(data['median_total_daily_pool_usd'])} долларов. "
        f"Рынков со ставкой от 20 долларов хотя бы в одной наблюдавшейся минуте — {len(rows)}. "
        f"Публичная лента сделок покрывает {data['complete_public_trade_minutes']} минут из {stop - start}.",
        "",
        "Расчёт предполагает пустую позицию и две заявки минимального размера по лучшей цене покупки каждого исхода (k=0). "
        "Время среза задано фактическим ответом API внутри минуты. В историческом протоколе балл берётся на 30-й секунде. Очередь заявок, исполнение до выборки, результат сделок "
        "и фактическая выплата здесь неизвестны. Показанные доллары в день — валовая проекция.",
        "",
        "В рейтинге доход каждого известного доступного среза делится на одновременный залог. "
        "Эти значения суммируются и делятся на всю длину окна. Пропуски, выход из полосы и превышение 200 долларов "
        "ничего не добавляют к числителю. Рынок допускается в пределах UTC-дня по стоимости в первую наблюдавшуюся "
        "валидную минуту дня. За дни, увиденные частично, суточный порог выплаты в 1 доллар установить нельзя. "
        "В JSON отдельно доступны оценки на валидных минутах, пропуски и сумма расчётных начислений по частям UTC-дней.",
        "",
        "Для балла конкурентов одна копия канонического стакана проверяется по лучшим ценам второго токена. "
        "Уровни не меньше минимума внутри полосы входят с полным размером; консервативная граница учитывает неизвестное "
        "распределение заявок по участникам. Сумма ставок /multi за наблюдаемую UTC-дату имеет приоритет; "
        "минуты с резервным источником /current помечены по каждому рынку.",
        "",
        "## Двадцать крупнейших расчётных наград на доллар залога",
        "",
        "| Рынок | Семейство | Валидные доступные минуты | Медиана чужого балла | Доля на валидных минутах | $/день за окно | $/день на $1 | Видимые сделки |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cid in data["top20"]:
        m = rows[cid]
        label = m["slug"] or cid
        lines.append(
            f"| {label} | {m['family']} | {m['affordable_valid']} | {fmt(m['median_competitor_score'])} "
            f"| {fmt(m['share_on_affordable_valid_minutes'])} | {fmt(m['gross_usd_per_day_over_window'])} "
            f"| {fmt(m['gross_daily_per_collateral_dollar_over_window'])} | {m['public_trades_observed'] if m['public_trades_observed'] is not None else '—'} |"
        )
    lines.extend(
        [
            "",
            "## По семействам",
            "",
            "Пулы учитывают видимые уникальные рынки с положительной ставкой. Плавающая пагинация может пропускать рынки; повторы и противоречивые параметры помечены поминутно в JSON. Отношения рассчитаны для рынков от 20 долларов в день. "
            "В колонках объёма указан долларовый залог квалифицирующихся чужих уровней в полосе. Рыночные медианы "
            "с нулевой глубиной в распределение отношения не входят; количество включённых рынков указано отдельно.",
            "",
            "| Семейство | Сумма пулов, медиана $/день | Рынков от $20 | Рынков с глубиной | Ставка/глубина, P10 / P50 / P90 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for family, row in sorted(data["families"].items()):
        v = row["rate_over_depth"]
        lines.append(
            f"| {family} | {fmt(row['median_total_pool_usd_day'])} | {row['markets_R20']} | {v['n']} "
            f"| {fmt(v['p10'])} / {fmt(v['median'])} / {fmt(v['p90'])} |"
        )
    lines.extend(
        [
            "",
            "Полная таблица по каждому рынку, настройки и источники по числу минут, интервалы без данных "
            "и охват ленты сделок находятся в соседнем JSON. SHA-256 набора минутных файлов указан там же.",
        ]
    )
    return "\n".join(lines) + "\n"


def publish(root, hours, out=REPORTS):
    plan = json.loads((root / "campaign.json").read_text())
    start = plan["start_minute"]
    stop = start + hours * 60
    if stop > plan["end_minute"] or time.time() < stop * 60:
        raise ValueError("window has not ended")
    data = calculate(root, start, stop)
    if not data["coverage"]:
        raise ValueError("no sealed book snapshots")
    out.mkdir(parents=True, exist_ok=True)
    for suffix, body in (
        ("md", render(data)),
        (
            "json",
            json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
        ),
    ):
        file = out / f"live-{hours}h.{suffix}"
        tmp = file.with_suffix(f".{suffix}.tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(file)
    return dict(
        hours=hours,
        markets=len(data["markets"]),
        full_census_minutes=data["closed_universe_minutes"],
        complete_trade_minutes=data["complete_public_trade_minutes"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", required=True, type=int, choices=(2, 24))
    args = parser.parse_args()
    print(json.dumps(publish(ROOT, args.hours)))
