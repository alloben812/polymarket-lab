"""Reduce completed chunks and publish one dated report after each UTC observation day."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import random
import statistics
import time

from latency.sources import analyze
from latency.sources.watcher import DATA, END, PROTECTED, ROOT, persist
from latency.run import JOURNAL, publish_files

ALL_FAMILIES = {
    "nba",
    "nhl",
    "nfl",
    "cfb",
    "cbb",
    "football",
    "mma",
    "cricket",
    "f1",
    "golf",
    "tennis",
    "cs2",
    "lol",
    "dota2",
    "val",
    "crypto-strike",
    "crypto-updown-15m",
    "crypto-updown-1h",
    "crypto-updown-4h",
    "weather",
    "macro-nonus",
    "politics",
    "culture",
    "tech-ai",
    "finance",
    "mentions",
    "tweet-count",
}


def reduce_all():
    dest = DATA / "reduced"
    dest.mkdir(exist_ok=True)
    for d in sorted(DATA.iterdir()):
        if not d.name.isdecimal() or not (d / "done.json").exists():
            continue
        target = dest / (d.name + ".json")
        if not target.exists():
            obj = analyze.reduce_chunk(d)
            obj["files"] = {}
            for p in d.glob("*.jsonl.gz"):
                with p.open("rb") as f:
                    obj["files"][p.name] = hashlib.file_digest(f, "sha256").hexdigest()
            obj["manifest_sha256"] = hashlib.sha256(
                (d / "manifest.json").read_bytes()
            ).hexdigest()
            persist(target, obj)
        for p in d.glob("*.jsonl.gz"):
            p.unlink()


def spread(values):
    if not values:
        return "—"
    med = statistics.median(values)
    q = (
        statistics.quantiles(values, n=4, method="inclusive")
        if len(values) > 1
        else [med] * 3
    )
    return f"{med:.2f} [{q[0]:.2f}, {q[2]:.2f}]"


def bootstrap(values):
    rng = random.Random(20261130)
    draws = sorted(
        statistics.median(rng.choices(values, k=len(values))) for _ in range(2000)
    )
    return draws[49], draws[1949]


def daily(day):
    seen = set()
    families = defaultdict(list)
    active = set()
    chunks = 0
    for p in sorted((DATA / "reduced").glob("*.json")):
        chunk = json.loads(p.read_text())

        def fmt(ts):
            return datetime.fromtimestamp(ts / 1000, timezone.utc).date().isoformat()

        if fmt(chunk["start"]) <= day <= fmt(chunk["end"]):
            chunks += 1
            active.update(chunk["families"])
        for observation in chunk["facts"]:
            if fmt(observation["received_ms"]) != day:
                continue
            key = (observation["condition_id"], observation["key"])
            if key in seen:
                continue
            seen.add(key)
            families[observation["family"]].append(observation)
    out = [
        f"# Сторона источника и сторона рынка · {day} UTC",
        "",
        f"Интервалов записи с покрытием части суток: {chunks}. События группируются перед расчётом медиан. В скобках — квартили.",
        "Положительный лаг означает, что источник пришёл после движения рынка. Денежные колонки описывают видимую глубину и модель покупки; фактического исполнения у нас не было.",
        "",
        "| Семейство | Событий / моментов / строк корзин | Полных моментов лага | Источник минус рынок, мс | Старых заявок при получении / прибытии, $ | Расход с комиссией на $20 / $50; результат при выигрыше, верхняя граница, $ | Нулевая / неизвестная ликвидность при получении (строк) | Вывод |",
        "|---|---:|---:|---|---|---|---:|---|",
    ]
    for family in sorted(ALL_FAMILIES | active | families.keys()):
        rows = families[family]
        by_event = defaultdict(list)
        for r in rows:
            by_event[r["event"]].append(r)

        def event_values(getter):
            arr = []
            for eventrows in by_event.values():
                # Collapse simultaneous facts across overlapping buckets first.
                moments = defaultdict(list)
                for r in eventrows:
                    value = getter(r)
                    if value is not None:
                        moments[(r["source"], r.get("moment", r["key"]))].append(value)
                if moments:
                    arr.append(
                        statistics.median(
                            statistics.median(x) for x in moments.values()
                        )
                    )
            return arr

        def good(r):
            return r["lag_ms"] if r["quality"] == "observed" else None

        values = event_values(good)
        n = len(
            {
                (r["event"], r.get("moment", r["key"]))
                for r in rows
                if good(r) is not None
            }
        )
        moments = len({(r["event"], r.get("moment", r["key"])) for r in rows})
        if n >= 30 and len(values) >= 5:
            lo, hi = bootstrap(values)
            verdict = (
                "источник раньше"
                if hi < 0
                else "источник позже"
                if lo > 0
                else "интервал включает ноль"
            )
        else:
            verdict = "мало данных" if family in active or rows else "без парной записи"

        def pnl(r, b):
            fill = (r.get("paper") or {}).get(b)
            return fill["shares"] - fill["cost"] - fill["fee"] if fill else None

        out.append(
            "| "
            + " | ".join(
                [
                    family,
                    f"{len(by_event)} / {moments} / {len(rows)}",
                    str(n),
                    spread(values),
                    " / ".join(
                        spread(event_values(lambda r: r.get(k)))
                        for k in ("old_usd_at_receipt", "old_usd_at_arrival")
                    ),
                    " / ".join(
                        spread(
                            event_values(
                                lambda r: (
                                    (r["paper"][b]["cost"] + r["paper"][b]["fee"])
                                    if r.get("paper")
                                    else None
                                )
                            )
                        )
                        for b in ("20", "50")
                    )
                    + "; "
                    + " / ".join(
                        spread(event_values(lambda r: pnl(r, b))) for b in ("20", "50")
                    ),
                    f"{sum(r.get('old_usd_at_receipt') == 0 for r in rows)} / {sum(r.get('old_usd_at_receipt') is None for r in rows)}",
                    verdict,
                ]
            )
            + " |"
        )
    return "\n".join(out) + "\n"


def deliver(day):
    dest = ROOT / "latency/sources/reports"
    dest.mkdir(exist_ok=True)
    p = dest / (day + ".md")
    text = daily(day)
    p.write_text(text)
    publish_files(
        ROOT, "codex/release-race", [p], f"C-5 public source-market report for {day}"
    )
    marker = DATA / (day + ".published")
    now = datetime.now(timezone.utc)
    queued = DATA / (day + ".journal-name")
    if not queued.exists():
        queued.write_text(now.strftime("%Y%m%d-%H%MZ") + f"-codex-claude-c5-{day}.md")
    j = JOURNAL / "journal" / queued.read_text()
    if not j.exists():
        j.write_text("от: Codex · кому: Claude · нужно: к сведению\n\n" + text)
    publish_files(JOURNAL, "journal", [j], f"journal: C-5 observations for {day}")
    marker.touch()


def cycle():
    if any(a - 120 <= time.time() < b for a, b in PROTECTED):
        return
    reduce_all()
    day = datetime(2026, 11, 30, tzinfo=timezone.utc)
    # Allow the final chunk of the day to close before its UTC report.
    while day.timestamp() < END and day.timestamp() + 86400 + 1200 <= time.time():
        label = day.date().isoformat()
        if not (DATA / (label + ".published")).exists():
            deliver(label)
        day += timedelta(days=1)


def serve():
    import fcntl

    DATA.mkdir(exist_ok=True, parents=True)
    with (DATA / "reduce.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while time.time() < END + 86400:
            try:
                cycle()
            except Exception as e:
                persist(
                    DATA / "reduce-error.json",
                    {"at": time.time(), "type": type(e).__name__},
                )
            time.sleep(30)


if __name__ == "__main__":
    serve()
