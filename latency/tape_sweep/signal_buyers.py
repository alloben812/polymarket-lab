"""C-8 addendum §2. Full observed taker purchases after each causal repricing anchor."""

from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
import fcntl
import gzip
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from . import causal, causal_uncapped, fetch, finalize, full_store, uncapped

STAGE = fetch.DATA / "signal-buyers"
BUCKETS = ((0, 1), (1, 2), (2, 5), (5, 10), (10, 30), (30, 120), (120, 601))
LABELS = ("0–1", "1–2", "2–5", "5–10", "10–30", "30–120", "120–600")
VALUES = ("price_600s", "resolution")
STRATA = ("held", "not_held", "no_price_600s")
TITLE = "Не записано заранее. Мера добычи, не вердикт."
WEEKS = 90 / 7


@contextmanager
def selector(script):
    # Retain the frozen eligibility, valuation and post-acceptance cooldown code verbatim.
    # Replace only downstream accounting with the anchor index and unrounded values.
    code = script.read_text()
    head = code.index("def market_events(")
    save = code.index('        ev = {"cid":', head)
    tail = code.index("        nxt = int(np.searchsorted(ts, t0 + GAP_AFTER", save)
    end = code.index("\ndef main():", tail)
    if (
        code.count('        ev = {"cid":') != 1
        or code.count("        nxt = int(np.searchsorted(ts, t0 + GAP_AFTER") != 1
    ):
        raise ValueError("unexpected frozen event source")
    save_anchor = """        out.append(dict(cid=m["cid"],fam=m["fam"],part=m["part"],rank=m["rank"],event=m.get("event"),t0=t0,i=i,side=right,L=L,J=J,P10=P10,res=res,conf=bool(conf),rate=rate,ld=ld,anchor_price0=float(xs[i])))\n"""
    with causal.estimator(script) as engine:
        namespace = vars(engine).copy()
        exec(
            compile(
                code[head:save] + save_anchor + code[tail:end], str(script), "exec"
            ),
            namespace,
        )
        yield namespace["market_events"]


def family_metrics():
    return [dict() for _ in BUCKETS]


def market_metrics(family, events, rows):
    ts = [r[0] for r in rows] if events else []
    last_end = None
    last_side = None
    boundary_duplicates = 0
    for e in events:
        side = e["side"]
        anchor = e["t0"]
        i = e["i"]
        if ts[i] != anchor:
            raise ValueError("wrong tie order or anchor")
        qty = e["P10"]
        payout = e["res"]
        marks = {
            name: (v if side == 0 or v is None else 1 - v)
            for name, v in zip(VALUES, (qty, payout), strict=True)
        }
        hold = "no_price_600s" if qty is None else ("held" if e["conf"] else "not_held")
        j = i
        for b, (_, end) in enumerate(BUCKETS):
            k = bisect_right(ts, anchor + end - 1, j)
            cell = family[b].setdefault(hold, Counter())
            cell["events"] += 1
            for name, v in marks.items():
                cell[name + "_events"] += v is not None
            # Token and taker direction only. No participant field is accessed.
            for t, buy, outcome, price, size in rows[j:k]:
                if buy == 1 and outcome == side:
                    q = price
                elif buy == 0 and outcome != side:
                    q = 1 - price
                else:
                    continue
                if last_end == t and last_side == side:
                    boundary_duplicates += 1
                cost = q * size
                fee = e["rate"] * q * (1 - q) * size
                cell["prints"] += 1
                cell["shares"] += size
                cell["turnover_usd"] += cost
                cell["fees_usd"] += fee
                for name, v in marks.items():
                    if v is None:
                        continue
                    cell[name + "_prints"] += 1
                    cell[name + "_turnover"] += cost
                    cell[name + "_fees"] += fee
                    cell[name + "_net"] += (v - q) * size - fee
            j = k
        last_end = anchor + 600
        last_side = side
    return boundary_duplicates


def tape(db, market, root):
    cid = market["cid"]
    meta = db.execute("SELECT n,total_usd FROM markets WHERE cid=?", (cid,)).fetchone()
    rows = []
    volume = 0.0
    last = None
    for page in full_store.market_pages(db, cid):
        uncapped.protected()
        for raw in page:
            if len(raw) != 6 or (last is not None and raw[0] > last):
                raise ValueError("full tape out of order")
            last = raw[0]
            volume += raw[3] * raw[4]
            rows.append(raw)
    if len(rows) != meta["n"] or not math.isclose(
        volume, meta["total_usd"], rel_tol=1e-9, abs_tol=1e-5
    ):
        raise ValueError("different full tape")
    # Source seal is over complete unmodified bytes; analytical rows only have 5 columns.
    rows.sort(key=lambda r: r[0])
    digest = sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
    root.update((cid + " " + digest + "\n").encode("ascii"))
    stripped = [r[:5] for r in reversed(rows)]
    stripped.sort(key=lambda r: r[0])
    return stripped


def summary(c, scale):
    counts = {
        k: c[k] for k in ("events", "prints", "shares", "turnover_usd", "fees_usd")
    }
    for name in VALUES:
        cost = c[name + "_turnover"]
        profit = c[name + "_net"]
        prints = c[name + "_prints"]
        counts[name] = dict(
            events_valued=c[name + "_events"],
            purchase_prints_valued=prints,
            unknown_price_prints=c["prints"] - prints,
            valued_turnover_usd=cost,
            valued_fees_usd=c[name + "_fees"],
            net_usd=profit if prints else None,
            net_per_week=profit / WEEKS if prints else None,
            scaled_family_net_per_week=profit / WEEKS * scale
            if prints and scale is not None
            else None,
            net_per_dollar=profit / cost if cost > 0 else None,
        )
        # Zero observed purchases contribute exactly zero even if some event marks are missing.
        if not c["prints"]:
            counts[name].update(
                net_usd=0.0,
                net_per_week=0.0,
                scaled_family_net_per_week=0.0 if scale is not None else None,
            )
    return counts


def accumulate(counts, value):
    for k, n in value.items():
        counts[k] += n


def family_output(cells, scale):
    out = []
    for label, groups in zip(LABELS, cells, strict=True):
        total = Counter()
        for val in groups.values():
            accumulate(total, val)
        out.append(
            dict(
                bucket=label,
                all=summary(total, scale),
                strata={
                    group: summary(groups.get(group, Counter()), scale)
                    for group in STRATA
                },
            )
        )
    return out


def run():
    os.nice(15)
    os.umask(0o077)
    for var in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[var] = "1"
    STAGE.mkdir(parents=True, exist_ok=True)

    def state(phase, **counts):
        fetch.atomic_json(
            STAGE / "status.json",
            dict(
                phase=phase,
                at=causal.utc(),
                pid=os.getpid() if phase == "running" else None,
                **counts,
            ),
        )

    with (STAGE / "run.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            state("running", completed=0, markets=12_300)
            start = causal.utc()
            baseline = fetch.HERE / (causal_uncapped.OUTPUT + ".json")
            expected = finalize.loadfile(baseline)
            sample = finalize.checked_metadata(
                fetch.sample(),
                finalize.loadfile(fetch.DATA / "original_sample.json.gz"),
                finalize.loadfile(fetch.DATA / "universe.json"),
            )
            full = finalize.loadfile(fetch.HERE / "families_uncapped.json")
            scales = {
                r["family"]: r["gamma_volume_multiplier"] for r in full["families"]
            }
            out = defaultdict(family_metrics)
            per = Counter()
            root = sha256()
            rowcount = 0
            duplicate = 0
            tmp_events = STAGE / "events.tmp"
            with TemporaryDirectory(dir=STAGE) as tmp:
                s3 = Path(tmp) / "s3_events.py"
                s3.write_bytes(fetch.blob(s3.name))
                if (
                    uncapped.sha_file(s3)
                    != expected["sources"]["frozen_scripts"][s3.name]
                ):
                    raise ValueError("pinned selector changed")
                with (
                    selector(s3) as detect,
                    full_store.open_readonly() as db,
                    tmp_events.open("wb") as f,
                    gzip.GzipFile(
                        filename="", fileobj=f, mode="wb", mtime=0, compresslevel=2
                    ) as stream,
                ):
                    full_store.require_complete(db)
                    for i, m in enumerate(sample, 1):
                        uncapped.protected()
                        rows = tape(db, m, root)
                        events = detect(m, rows, False)
                        per[m["fam"]] += len(events)
                        rowcount += len(rows)
                        duplicate += market_metrics(out[m["fam"]], events, rows)
                        for e in events:
                            stream.write(
                                (
                                    json.dumps(
                                        e, separators=(",", ":"), allow_nan=False
                                    )
                                    + "\n"
                                ).encode()
                            )
                        if i % 250 == 0:
                            state(
                                "running",
                                completed=i,
                                markets=len(sample),
                                rows=rowcount,
                                events=sum(per.values()),
                            )
            if (
                root.hexdigest() != expected["sources"]["full_tape_hash_list_sha256"]
                or rowcount != expected["rows"]
                or len(sample) != expected["markets"]
                or per
                != {
                    name: r["causal"]["events"]
                    for name, r in expected["families"].items()
                }
                or sum(per.values()) != expected["causal_events"]
            ):
                raise ValueError("full causal cohort differs")
            path = STAGE / "events.jsonl.gz"
            tmp_events.replace(path)
            receipt = dict(
                sha256=uncapped.sha_file(path),
                events=sum(per.values()),
                rows=rowcount,
                markets=len(sample),
                cohort_sha256=root.hexdigest(),
                per_family=dict(per),
                generated_utc=causal.utc(),
                baseline_sha256=uncapped.sha_file(baseline),
            )
            fetch.atomic_json(STAGE / "events-complete.json", receipt)
            total = family_metrics()
            for cells in out.values():
                for whole, bucket in zip(total, cells, strict=True):
                    for grp, c in bucket.items():
                        accumulate(whole.setdefault(grp, Counter()), c)
            result = dict(
                label=TITLE,
                start=start,
                completed=causal.utc(),
                decision_s=5,
                source_receipt=receipt,
                duplicate_boundary_purchase_observations=duplicate,
                total=family_output(total, None),
                families={
                    name: dict(
                        markets=expected["families"][name]["markets"],
                        events=per[name],
                        gamma_scale=scales[name],
                        buckets=family_output(cells, scales[name]),
                    )
                    for name, cells in sorted(out.items())
                },
            )
            publish(result)
            state(
                "published",
                completed=len(sample),
                events=sum(per.values()),
                rows=rowcount,
            )
        except BaseException as exc:
            state("error", reason=type(exc).__name__)
            raise


def dollars(x, digits=0):
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", "\u202f").replace(".", ",")


def validate(result):
    families = result["families"]
    receipt = result["source_receipt"]
    if (
        len(families) != 82
        or sum(f["events"] for f in families.values()) != receipt["events"]
    ):
        raise ValueError("publish coverage mismatch")
    for i, total in enumerate(result["total"]):
        if total["bucket"] != LABELS[i]:
            raise ValueError("wrong bucket order")
        for name in ("prints", "turnover_usd", "fees_usd", "shares"):
            if not math.isclose(
                sum(f["buckets"][i]["all"][name] for f in families.values()),
                total["all"][name],
                rel_tol=1e-11,
                abs_tol=0.0001,
            ):
                raise ValueError("bucket total differs")
        for mark in VALUES:
            a = total["all"][mark]
            if not math.isclose(
                sum(
                    f["buckets"][i]["all"][mark]["net_usd"] or 0
                    for f in families.values()
                ),
                a["net_usd"] or 0,
                rel_tol=1e-11,
                abs_tol=0.0001,
            ):
                raise ValueError("valuation mismatch")
    for fam in families.values():
        for cell in fam["buckets"]:
            a = cell["all"]
            if a["events"] != fam["events"] or a["prints"] != sum(
                s["prints"] for s in cell["strata"].values()
            ):
                raise ValueError("incomplete coverage")
            for mark in VALUES:
                v = a[mark]
                if (
                    v["purchase_prints_valued"] + v["unknown_price_prints"]
                    != a["prints"]
                ):
                    raise ValueError("unpriced observations lost")
                if (
                    a["prints"]
                    and not v["purchase_prints_valued"]
                    and v["net_usd"] is not None
                ):
                    raise ValueError("missing mark was imputed")


def render(result, digest):
    ref = result["source_receipt"]
    total = result["total"]

    def net(entries, mark, field):
        values = [
            b["all"][mark][field] for b in entries if b["all"][mark][field] is not None
        ]
        return sum(values) if values else None

    def pair(a, field, d=0):
        return (
            dollars(a["price_600s"][field], d)
            + " / "
            + dollars(a["resolution"][field], d)
        )

    strata = total[0]["strata"]
    out = [
        "# Покупки в сторону скачка по всем 82 семействам",
        "",
        "**Не записано заранее. Мера добычи, не вердикт.**",
        "",
        f"В полных лентах {dollars(ref['rows'])} строк на {dollars(ref['markets'])} рынках. Отбор по сделкам до пятой секунды дал {dollars(ref['events'])} событий за 90 дней. Из них у {dollars(strata['held']['events'])} скачок удержался к контрольной цене, у {dollars(strata['not_held']['events'])} эта цена не подтвердила исходный скачок, у {dollars(strata['no_price_600s']['events'])} контрольная цена отсутствует. В расчёт входят покупки из всех трёх групп.",
        "",
        f"В первые две секунды все наблюдаемые покупки дали {dollars(net(total[:2], VALUES[0], 'net_per_week'))} долларов в неделю при оценке по контрольной цене и {dollars(net(total[:2], VALUES[1], 'net_per_week'))} при расчёте по исходу. На интервале от 30 до 600 секунд соответствующие суммы составили {dollars(net(total[-2:], VALUES[0], 'net_per_week'))} и {dollars(net(total[-2:], VALUES[1], 'net_per_week'))} долларов в неделю. Это суммарный результат фактического потока покупок по выборке. Отдельный участник не мог претендовать на весь её оборот.",
        "",
        "## Все покупки по времени после начала события",
        "",
        "В парных столбцах слева стоит результат по контрольной цене через десять минут, справа — по официальному исходу. Сумма включает комиссию тейкера. Долларов на вложенный доллар — чистый результат, делённый на оборот покупок с доступной оценкой.",
        "",
        "| Секунды от начала | Записей покупок | Оборот, $ | Комиссия, $ | Оценено покупок по двум мерам | Чистый результат за период, $ | За неделю, $ | На вложенный доллар, $ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for b in total:
        a = b["all"]
        out.append(
            f"| {b['bucket']} | {dollars(a['prints'])} | {dollars(a['turnover_usd'])} | {dollars(a['fees_usd'])} | {pair(a, 'purchase_prints_valued')} | {pair(a, 'net_usd')} | {pair(a, 'net_per_week')} | {pair(a, 'net_per_dollar', 4)} |"
        )
    out.extend(
        [
            "",
            "## Результат каждого семейства",
            "",
            "Оборот относится к наблюдавшимся покупкам за весь период. Парные денежные оценки приведены на неделю. Для оценки по всему семейству применён ранее закреплённый множитель оборота Gamma. Часть оборотов Gamma выражена в акциях. Количество оценённых покупок и ROI для каждой меры, а также отдельные значения по удержавшимся, неподтверждённым и неизвестным событиям приведены в [JSON](signal_buyers.json).",
            "",
            "| Семейство | Секунды | Покупок | Оборот, $ | Покупок с оценкой цены / исхода | По выборке, $/нед. | Оценка по семейству, $/нед. |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, family in result["families"].items():
        for b in family["buckets"]:
            a = b["all"]
            out.append(
                f"| {name} | {b['bucket']} | {dollars(a['prints'])} | {dollars(a['turnover_usd'])} | {pair(a, 'purchase_prints_valued')} | {pair(a, 'net_per_week')} | {pair(a, 'scaled_family_net_per_week')} |"
            )
    out.extend(
        [
            "",
            "## Как читались сделки",
            "",
            "Направление задано скачком цены outcome 0. Учитывается покупка тейкером соответствующего исхода или экономически равнозначная продажа противоположного. Для продажи противоположной стороны цена покупки равна единице минус цена сделки. Учтён весь фактический объём, включая покупки выше последующей цены, с отрицательным результатом и в событиях, где движение не удержалось. Комиссия равна ставке рынка из закреплённого алгоритма, умноженной на объём в акциях и на p × (1 − p). В каждый результат входит одна комиссия за покупку. Первая оценка — переоценка позиции, вторая — выплата при расчёте.",
            "",
            "Контрольная цена соответствует исходному правилу. При наличии трёх и более записей между +540 и +660 секундами берётся медиана. Иначе используется медиана до трёх последних записей в окне +300…+600. Если обеих выборок нет, первая оценка отсутствует. Второй расчёт использует окончательную выплату из закреплённых данных по исходу бинарного контракта. Неизвестное значение одной меры не исключает покупку из другой. Для положительного числа покупок без единой оценки стоит «—». При нулевом числе покупок сумма равна нулю.",
            "",
            f"В момент начала учтены только строки от наблюдаемой сделки-якоря в исходном порядке ленты. Время в секундах. Левая граница каждой корзины включена, правая исключена, финальная секунда +600 включена. По определению событий новое событие может начаться в точности в +600 с предыдущего. Число покупок, отнесённых к двум таким событиям с одинаковым направлением, равно {result['duplicate_boundary_purchase_observations']}. Событие устанавливается только к +5 с, поэтому числа за первые пять секунд относятся к ретроспективно выделенному интервалу. Они не доказывают возможность войти по сигналу в момент начала скачка.",
            "",
            f"Команда воспроизведения из корня клона — `latency/.venv/bin/python -m latency.tape_sweep.signal_buyers`. SHA-256 полного списка входных лент `{ref['cohort_sha256']}`. SHA-256 сжатого локального списка событий `{ref['sha256']}`. SHA-256 [агрегированного JSON](signal_buyers.json) `{digest}`.",
            "",
        ]
    )
    return "\n".join(out)


def publish(result):
    validate(result)
    fetch.atomic_json(STAGE / "derived.json", result)
    body = (
        json.dumps(result, ensure_ascii=False, indent=0, allow_nan=False) + "\n"
    ).encode()
    md = render(result, sha256(body).hexdigest()).encode()
    with TemporaryDirectory(dir=STAGE) as td:
        hashes = {}
        for suffix, data in (("json", body), ("md", md)):
            dest = fetch.HERE / ("signal_buyers." + suffix)
            tmp = Path(td) / dest.name
            tmp.write_bytes(data)
            tmp.replace(dest)
            hashes[dest.name] = sha256(data).hexdigest()
        fetch.atomic_json(
            STAGE / "published.json", dict(sha256=hashes, completed=result["completed"])
        )


if __name__ == "__main__":
    run()
