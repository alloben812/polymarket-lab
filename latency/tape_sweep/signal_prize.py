"""Offline C-8 post-hoc signal-prize map using the sealed causal event cohort."""

from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import UTC, datetime
import fcntl
import gzip
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from latency.run import write_json
from . import fetch, full_store, uncapped

HERE = Path(__file__).resolve().parent
D = (5, 15, 30, 60, 120)
B = (50, 500, 5000)
SCENARIOS = (
    ("B0", "P10"),
    ("B0", "settlement"),
    ("C1", "P10"),
    ("C1", "settlement"),
    ("C2", "settlement"),
)
SPLITS = {"all": 90, "early": 45, "late": 45}
SHAPE = len(D) * len(B)
DRAW_COUNT = 2000
CI_P = [5, 95]
SEED = 7
LABEL = "Не записано заранее; мера добычи, не вердикт."
RULE = HERE / "signal_prize_protocol.md"
OUTPUT_FILES = [
    "signal_prize_table.jsonl.gz",
    "signal_prize_accuracy.jsonl.gz",
    "signal_prize.md",
]


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds")


def cluster_labels(events):
    """Frozen s4 rule: 120 s from first print of the event slug, then family/second union."""
    parents = list(range(len(events)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    def join(i, j):
        parents[root(i)] = root(j)

    latest = {}
    seconds = {}
    for i in sorted(range(len(events)), key=lambda j: events[j]["t0"]):
        e = events[i]
        k = (e["fam"], e["event"] or e["cid"])
        t = e["t0"]
        first = latest.get(k)
        if first is None or t - first[0] > 120:
            latest[k] = (t, i)
        else:
            join(i, first[1])
        other = seconds.setdefault((e["fam"], t), i)
        join(i, other)
    return [root(i) for i in range(len(events))]


def fills(rows, ts, arrival, side, rate):
    """Isolated budgets share one chronological sequence of half-print capacities."""
    spend = np.zeros(len(B))
    fees = np.zeros(len(B))
    shares = np.zeros(len(B))
    ceiling = None
    lo, hi = bisect_left(ts, arrival), bisect_left(ts, arrival + 30)
    for _, buy, oi, raw, size in rows[lo:hi]:
        if (buy == 1) != (oi == side):
            continue
        q = raw if oi == side else 1 - raw
        if q <= 0:
            continue
        if ceiling is None:
            ceiling = q + 0.02
        if q > ceiling + 1e-12:
            continue
        for j, budget in enumerate(B):
            take = min(size * 0.5, max(0.0, (budget - spend[j]) / q))
            spend[j] += q * take
            fees[j] += rate * q * (1 - q) * take
            shares[j] += take
        if spend[-1] >= B[-1] - 1e-9:
            break
    return spend, fees, shares


def market_events(db, out, by_market, notify):
    scored = 0
    for idx, (cid, batch) in enumerate(by_market.items(), 1):
        uncapped.protected()
        # The archive pages are newest first. Reversal is exactly the frozen stable
        # sort/reverse/stable sort, including prints at identical seconds. Drop identity at once.
        rows = [r[:5] for page in full_store.market_pages(db, cid) for r in page]
        rows.reverse()
        times = [r[0] for r in rows]
        if any(b < a for a, b in zip(times, times[1:])):
            raise ValueError("time reversal in sealed market tape")
        for e in batch:
            r = rows[e["i"]]
            p = r[3] if r[2] == 0 else 1 - r[3]
            if r[0] != e["t0"] or not math.isclose(p, e["anchor_price0"], abs_tol=1e-8):
                raise ValueError("causal anchor and sealed trade ordering differ")
            winning = None if e["res"] is None else int(1 - e["res"])
            eligible_sides = {e["side"]}
            if winning is not None:
                eligible_sides.add(winning)
            by_side = {}
            for side in sorted(eligible_sides):
                by_side[side] = np.concatenate(
                    [
                        np.stack(
                            fills(rows, times, e["t0"] + d + e["ld"], side, e["rate"]),
                            axis=0,
                        )
                        for d in D
                    ],
                    axis=1,
                )
            out[e["fam"]].append((e, by_side))
            scored += 1
        if idx % 35 == 0 or idx == len(by_market):
            notify("reading_tapes", markets_read=idx, events_scored=scored)


def ratio(a, b):
    return a / b if b > 0 else None


def numeric(v):
    if v is None or not np.isfinite(v):
        return None
    return round(float(v), 10)


def percentiles(values):
    if values.size == 0:
        return [None, None]
    return [numeric(x) for x in np.percentile(values, CI_P)]


def frontier(win, other):
    """Payoff p*win+(1-p)*other. Give direction explicitly for unusual sign patterns."""
    if win is None or other is None:
        return None, "missing_class"
    if win == other:
        return (0.0, "all_accuracies") if win >= 0 else (None, "unreachable")
    if min(win, other) >= 0:
        return 0.0, "all_accuracies"
    if max(win, other) < 0:
        return None, "unreachable"
    t = -other / (win - other)
    return numeric(t), "at_least" if win > other else "at_most"


def packed(path):
    raw = path.open("wb")
    return raw, gzip.GzipFile(
        filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=6
    )


def emit(stream, obj):
    stream.write(
        (
            json.dumps(obj, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
            + "\n"
        ).encode()
    )


def aggregate(fam, part, series, multiplier, main, acc, overview):
    days = SPLITS[part]
    data = [(e, c) for e, c in series if part == "all" or e["part"] == part]
    clusters = sorted({e["cluster"] for e, c in data})
    idx = {k: i for i, k in enumerate(clusters)}
    # One set of bootstrap weights per cohort for paired comparisons. Zero trading
    # clusters remain present when an oracle abstains on every event in the cluster.
    n = len(clusters)
    rng = np.random.default_rng(SEED)
    weights = (
        rng.multinomial(n, [1 / n] * n, size=DRAW_COUNT).astype(float) if n else None
    )
    known = sum(e["P10"] is not None for e, _ in data)
    true = sum(e["P10"] is not None and e["conf"] for e, _ in data)
    for buyer, mark in SCENARIOS:
        pnl = np.zeros((n, SHAPE))
        den = np.zeros_like(pnl)
        spend = np.zeros(SHAPE)
        fee = np.zeros(SHAPE)
        share = np.zeros(SHAPE)
        filled = np.zeros(SHAPE, dtype=int)
        unmarked_filled = np.zeros_like(filled)
        true_pnl = np.zeros(SHAPE)
        other_pnl = np.zeros(SHAPE)
        true_n = other_n = eligible = marked = 0
        for e, quotes in data:
            genuine = e["P10"] is not None and bool(e["conf"])
            if (buyer == "C1" and not genuine) or (buyer == "C2" and e["res"] is None):
                continue
            eligible += 1
            side = int(1 - e["res"]) if buyer == "C2" else e["side"]
            cost, charged, shares = quotes[side]
            spend += cost
            fee += charged
            share += shares
            had_fill = shares > 0
            filled += had_fill
            p0 = e["P10"] if mark == "P10" else e["res"]
            if p0 is None:
                unmarked_filled += had_fill
                continue
            marked += 1
            value = p0 if side == 0 else 1 - p0
            net = shares * value - cost - charged
            k = idx[e["cluster"]]
            pnl[k] += net
            den[k] += cost
            if buyer == "B0" and e["P10"] is not None:
                if genuine:
                    true_pnl += net
                    true_n += 1
                else:
                    other_pnl += net
                    other_n += 1
        net = pnl.sum(axis=0)
        capital = den.sum(axis=0)
        if n:
            draws = weights @ pnl
            dollars = weights @ den
        for di, d in enumerate(D):
            for bi, b in enumerate(B):
                j = di * len(B) + bi
                weekly = float(net[j]) * 7 / days
                interval = percentiles(draws[:, j] * 7 / days) if n else [None, None]
                positive = dollars[:, j] > 0 if n else np.array([], dtype=bool)
                ratio_ci = (
                    percentiles(draws[positive, j] / dollars[positive, j])
                    if n
                    else [None, None]
                )
                row = dict(
                    family=fam,
                    part=part,
                    buyer=buyer,
                    mark=mark,
                    delay_s=d,
                    budget_usd=b,
                    causal_events=len(data),
                    clusters=n,
                    eligible=eligible,
                    mark_available=marked,
                    filled=int(filled[j]),
                    fill_fraction=numeric(ratio(filled[j], eligible)),
                    unmarked_filled=int(unmarked_filled[j]),
                    capital_filled_usd=numeric(spend[j]),
                    mean_capacity_usd=numeric(ratio(spend[j], eligible)),
                    fraction_budget_filled=numeric(ratio(spend[j], eligible * b)),
                    shares=numeric(share[j]),
                    fee_usd=numeric(fee[j]),
                    valued_capital_usd=numeric(capital[j]),
                    profit_usd=numeric(net[j]),
                    sample_usd_week=numeric(weekly),
                    family_volume_multiplier=numeric(multiplier),
                    family_usd_week=numeric(weekly * multiplier)
                    if multiplier is not None
                    else None,
                    profit_per_filled_dollar=numeric(ratio(net[j], capital[j])),
                    ci90_sample_usd_week=interval,
                    ci90_family_usd_week=[
                        numeric(v * multiplier)
                        if v is not None and multiplier is not None
                        else None
                        for v in interval
                    ],
                    ci90_profit_per_filled_dollar=ratio_ci,
                    bootstrap_draws_positive_capital=int(positive.sum()),
                )
                emit(main, row)
                if part == "all" and d == 5 and b == 50:
                    overview[fam][buyer, mark] = row
                if buyer == "B0":
                    gain = ratio(true_pnl[j], true_n)
                    other = ratio(other_pnl[j], other_n)
                    threshold, kind = frontier(gain, other)
                    emit(
                        acc,
                        dict(
                            family=fam,
                            part=part,
                            mark=mark,
                            delay_s=d,
                            budget_usd=b,
                            causal_events=len(data),
                            known_true_status=known,
                            true_jumps=true,
                            true_fraction_among_classified=numeric(ratio(true, known)),
                            unknown_true_status=len(data) - known,
                            true_valued_events=true_n,
                            other_valued_events=other_n,
                            mean_profit_true_usd=numeric(gain),
                            mean_loss_other_usd=numeric(-other)
                            if other is not None
                            else None,
                            breakeven_accuracy=threshold,
                            breakeven_condition=kind,
                        ),
                    )


def cohort(source):
    path = source / "events.jsonl.gz"
    receipt = json.loads((source / "events-complete.json").read_bytes())
    frozen = HERE / "causal_uncapped_r150.json"
    if not (
        uncapped.sha_file(path) == receipt["sha256"]
        and uncapped.sha_file(frozen) == receipt["baseline_sha256"]
    ):
        raise ValueError("causal event seal or published baseline changed")
    baseline = json.loads(frozen.read_bytes())
    with gzip.open(path, "rt") as f:
        events = [json.loads(line) for line in f]
    fam_counts = Counter(e["fam"] for e in events)
    expected = {f: r["causal"]["events"] for f, r in baseline["families"].items()}
    if (
        len(events) != receipt["events"]
        or len(events) != baseline["causal_events"]
        or len(expected) != 82
        or baseline["markets"] != receipt["markets"]
        or baseline["rows"] != receipt["rows"]
        or baseline["sources"]["full_tape_hash_list_sha256"] != receipt["cohort_sha256"]
        or {f: fam_counts[f] for f in expected} != expected
        or set(fam_counts) - set(expected)
    ):
        raise ValueError("event totals do not match published full causal cohort")
    sample_file = fetch.DATA / "original_sample.json.gz"
    if uncapped.sha_file(sample_file) != baseline["sources"]["sample_sha256"]:
        raise ValueError("frozen official settlement sample changed")
    with gzip.open(sample_file, "rt") as f:
        markets = {m["cid"]: m for m in json.load(f)}
    by_market = defaultdict(list)
    for e, cl in zip(events, cluster_labels(events)):
        if (
            e["part"] not in ("early", "late")
            or e["side"] not in (0, 1)
            or e["res"] not in (0, 1, None)
            or e["ld"] not in (0, 1)
            or not 0 <= e["rate"] <= 1
            or e["i"] < 0
        ):
            raise ValueError("unexpected causal event attributes")
        m = markets[e["cid"]]
        prices = [float(q) for q in (m.get("op") or [])]
        resolution = prices[0] if sorted(prices) == [0.0, 1.0] else None
        if e["res"] != resolution or any(
            e[k] != m[k] for k in ("fam", "rank", "part", "event")
        ):
            raise ValueError(
                "event differs from official outcome or frozen sample assignment"
            )
        e["cluster"] = cl
        by_market[e["cid"]].append(e)
    return by_market, receipt, baseline


def verify_files(temp, families):
    counts = {}
    for name in OUTPUT_FILES[:2]:
        observed = set()
        with gzip.open(temp / name, "rt") as f:
            for line in f:
                r = json.loads(line)
                row = (
                    r["family"],
                    r["part"],
                    r.get("buyer", "B0"),
                    r["mark"],
                    r["delay_s"],
                    r["budget_usd"],
                )
                if row in observed or r["family"] not in families:
                    raise ValueError("duplicate or unknown cell")
                observed.add(row)
                if r.get("buyer"):
                    if not (
                        0 <= r["filled"] <= r["eligible"] <= r["causal_events"]
                        and 0 <= r["unmarked_filled"] <= r["filled"]
                    ):
                        raise ValueError("inconsistent trade counts")
                    if (
                        r["capital_filled_usd"] > r["eligible"] * r["budget_usd"] + 1e-5
                        or r["valued_capital_usd"] > r["capital_filled_usd"] + 1e-5
                    ):
                        raise ValueError("exceeded displayed budget")
                    if r["buyer"] == "C2" and (
                        r["profit_usd"] < -1e-7 or r["unmarked_filled"]
                    ):
                        raise ValueError(
                            "invalid official-outcome oracle profit/coverage"
                        )
                    if r["profit_per_filled_dollar"] is not None and not math.isclose(
                        r["profit_usd"] / r["valued_capital_usd"],
                        r["profit_per_filled_dollar"],
                        rel_tol=1e-8,
                        abs_tol=1e-8,
                    ):
                        raise ValueError("ROI differs from valued-flow sums")
        expected = (
            len(families)
            * len(SPLITS)
            * len(D)
            * len(B)
            * (len(SCENARIOS) if "table" in name else 2)
        )
        if len(observed) != expected:
            raise ValueError("incomplete published grid")
        counts[name] = len(observed)
    return counts


def fmt(x):
    return "—" if x is None else f"{x:,.2f}".replace(",", " ").replace(".", ",")


def report(overview, receipt):
    def rank(field):
        return sorted(
            overview, key=lambda f: (-overview[f]["C2", "settlement"][field], f)
        )

    ordered = rank("sample_usd_week")
    lines = [
        "# Размер доступной покупки по полным лентам",
        "",
        LABEL,
        "",
        f"За 90 дней в {receipt['markets']:,} рынках и {len(overview)} семействах обнаружено {receipt['events']:,} причинных скачков. Исходная лента содержит {receipt['rows']:,} записей. Полный набор включает 45 вариантов входа, 18 450 строк размеров покупки и результата, 7 380 строк точности, в том числе отдельные половины по 45 дней.",
        "",
        "Для Б0 направление известно из первых пяти секунд ленты. С1 заранее знает, сохранился ли скачок к десятиминутной оценке. С2 заранее знает официальный исход. Таблица измеряет объём и цену действительно совершённых покупок, из которых модель берёт половину. Доход реального опережающего источника здесь не измерен.",
        "",
        "В каждой строке ниже время реакции — 5 секунд, дополнительно учитывается задержка площадки, размер заявки — $50. Прибыль выражена в долларах за неделю на выбранных рынках после комиссии. Ёмкость С2 — средняя набранная сумма на допустимое событие, включая отсутствие сделок. Интервал С2 охватывает 90% повторных выборок кластеров. ROI — результат на доллар набранных акций. Оценка всего семейства масштабируется по объёму из исходного перебора.",
        "",
        "| Покупатель и оценка | Допустимых событий | С покупкой | Покупок без оценки | Ёмкость, $ на событие | После комиссий, $/нед выборки | На набранный доллар, % |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    labels = {"B0": "Б0", "C1": "С1", "C2": "С2", "settlement": "исход", "P10": "P10"}
    for buyer, mark in SCENARIOS:
        rows = [overview[f][buyer, mark] for f in ordered]
        totals = {
            k: sum(r[k] for r in rows)
            for k in (
                "eligible",
                "filled",
                "unmarked_filled",
                "capital_filled_usd",
                "valued_capital_usd",
                "profit_usd",
                "sample_usd_week",
            )
        }
        eligible = totals["eligible"]
        roi = ratio(totals["profit_usd"], totals["valued_capital_usd"])
        lines.append(
            " | ".join(
                [
                    f"| {labels[buyer]}, {labels[mark]}",
                    str(eligible),
                    str(totals["filled"]),
                    str(totals["unmarked_filled"]),
                    fmt(ratio(totals["capital_filled_usd"], eligible)),
                    fmt(totals["sample_usd_week"]),
                    fmt(100 * roi if roi is not None else None) + " |",
                ]
            )
        )
    lines.extend(
        [
            "",
            "### По семействам",
            "",
            "| Семейство | Б0, P10 | Б0, исход | С1, P10 | С1, исход | С2, исход [90%] | Ёмкость С2, $ | ROI С2 | С2 по семейству, $/нед |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for fam in ordered:
        o = overview[fam]
        r = o["C2", "settlement"]
        lo, hi = r["ci90_sample_usd_week"]
        cols = [fmt(o[k]["sample_usd_week"]) for k in SCENARIOS[:4]]
        cols.extend(
            [
                f"{fmt(r['sample_usd_week'])} [{fmt(lo)}, {fmt(hi)}]",
                fmt(r["mean_capacity_usd"]),
                fmt(r["profit_per_filled_dollar"]),
                fmt(r["family_usd_week"]),
            ]
        )
        lines.append(f"| {fam} | " + " | ".join(cols) + " |")
    lines.extend(
        [
            "",
            "## Полные результаты",
            "",
            "В файле signal_prize_table.jsonl.gz одна строка на семейство, период, покупателя, горизонт оценки, задержку и бюджет. В ней есть расходы, комиссия, ёмкость, вероятность исполнения, результат на доллар, суммы за неделю по выборке и по семейству, а также интервалы. Поля eligible, filled и unmarked_filled показывают знаменатели и число покупок без наблюдаемой цены оценки. В этих случаях результат относится к измеренной части.",
            "",
            "В файле signal_prize_accuracy.jsonl.gz приведены число и доля настоящих скачков, средний выигрыш на настоящем, средний убыток на остальных и точность для нуля. Класс скачка неизвестен, когда нет оценки P10. Поле breakeven_condition различает нижнюю границу (at_least), верхнюю (at_most), все точности (all_accuracies), отсутствие подходящей точности (unreachable) и отсутствие сравнимых классов (missing_class). Зерно фиксировано; интервалы по ROI используют повторы, в которых были оценённые расходы, их число приведено в строке.",
            "",
            "Для следующей проверки заранее выбран срез С2/5 секунд/$50; в манифесте даны отдельно десять семейств по сумме в выборке и по пересчитанной сумме всего семейства. Числа после масштабирования зависят от допущения, что ликвидность и прибыль на доллар оборота похожи у выбранных и остальных рынков.",
            "",
        ]
    )
    return "\n".join(lines), ordered[:10], rank("family_usd_week")[:10]


def run():
    stage = fetch.DATA / "signal-prize"
    stage.mkdir(parents=True, exist_ok=True)
    with (stage / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        progress = dict(
            markets_total=12300,
            events_total=2889,
            families_total=82,
            event_markets=None,
            markets_read=0,
            events_scored=0,
            families_done=0,
        )

        def notify(phase, **data):
            progress.update(data)
            write_json(stage / "status.json", {**progress, "phase": phase, "at": utc()})

        try:
            os.nice(10)
            source = fetch.DATA / "signal-buyers"
            if not (source / "events-complete.json").exists():
                notify("waiting_for_events")
                return
            by_market, receipt, baseline = cohort(source)
            fullfile = HERE / "families_uncapped.json"
            if uncapped.sha_file(fullfile) != baseline["sources"]["full_report_sha256"]:
                raise ValueError("volume scale source differs from causal baseline")
            full = json.loads(fullfile.read_bytes())
            scales = {
                row["family"]: row["gamma_volume_multiplier"]
                for row in full["families"]
            }
            if set(scales) != set(baseline["families"]):
                raise ValueError("family scale roster differs")
            started = utc()
            notify("reading_tapes", event_markets=len(by_market))
            scored = defaultdict(list)
            with full_store.open_readonly() as db:
                full_store.require_complete(db)
                market_events(db, scored, by_market, notify)
            if sum(map(len, scored.values())) != receipt["events"]:
                raise ValueError("missing scored events")
            overview = defaultdict(dict)
            with TemporaryDirectory(dir=stage) as tmp:
                tmp = Path(tmp)
                f1, z1 = packed(tmp / OUTPUT_FILES[0])
                f2, z2 = packed(tmp / OUTPUT_FILES[1])
                with f1, z1, f2, z2:
                    for i, fam in enumerate(sorted(scales), 1):
                        uncapped.protected()
                        for part in SPLITS:
                            aggregate(
                                fam, part, scored[fam], scales[fam], z1, z2, overview
                            )
                        if i % 4 == 0 or i == len(scales):
                            notify("aggregating", families_done=i)
                cells = verify_files(tmp, set(scales))
                md, top, scaled = report(overview, receipt)
                (tmp / OUTPUT_FILES[2]).write_text(md, encoding="utf-8")
                evidence = dict(
                    label=LABEL,
                    started_utc=started,
                    finished_utc=utc(),
                    event_markets=len(by_market),
                    events=receipt["events"],
                    markets=receipt["markets"],
                    rows=receipt["rows"],
                    families=len(scales),
                    events_sha256=receipt["sha256"],
                    causal_baseline_sha256=receipt["baseline_sha256"],
                    family_scale_source_sha256=uncapped.sha_file(fullfile),
                    protocol_sha256=uncapped.sha_file(RULE),
                    implementation_sha256=uncapped.sha_file(Path(__file__)),
                    cells=cells,
                    top10_sample=top,
                    top10_scaled=scaled,
                    reporting_slice=dict(
                        buyer="C2", delay_s=5, budget_usd=50, mark="settlement"
                    ),
                    sha256={
                        name: uncapped.sha_file(tmp / name) for name in OUTPUT_FILES
                    },
                )
                for name in OUTPUT_FILES:
                    os.replace(tmp / name, HERE / name)
                write_json(HERE / "signal_prize_manifest.json", evidence)
            notify("complete", top10=top, sha256=evidence["sha256"])
        except Exception as exc:
            notify("error", reason=f"{type(exc).__name__}: {exc}"[:200])
            raise


if __name__ == "__main__":
    run()
