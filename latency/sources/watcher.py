"""Simultaneous public market/source observation, bounded through December 6 UTC."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import gzip
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException
from latency.market_capture import ReceiptConnection, WS, safe_events
from latency.sources.bindings import binding, bindings, instant
from latency.sources import quakes, source_clock
from latency.sources.feeds import candle_facts, sports_facts, weather_facts

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "latency/data/sources"
END = instant("2026-12-07T00:00:00Z") / 1000
UA = "timing-research/1.0"
PROTECTED = [
    (instant(a) / 1000, instant(b) / 1000)
    for a, b in [
        ("2026-12-01T14:50:00Z", "2026-12-01T15:10:00Z"),
        ("2026-12-04T13:20:00Z", "2026-12-04T13:40:00Z"),
        ("2026-12-09T18:50:00Z", "2026-12-09T19:10:00Z"),
        ("2026-12-10T13:20:00Z", "2026-12-10T13:40:00Z"),
    ]
]
LABEL = "lab.polymarket.c5-sources"


def ms():
    return time.time_ns() // 1_000_000


def persist(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False))
    tmp.replace(path)


def fetch(url):
    q = Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    with urlopen(q, timeout=8) as r:
        b = r.read(32_000_001)
        if len(b) > 32_000_000:
            raise ValueError("response size")
        return json.loads(
            gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        )


def until(t):
    while (left := t - time.time()) > 0:
        time.sleep(min(left, 1))


def groups(rows, key):
    out = defaultdict(list)
    for row in rows:
        if key in row:
            out[row[key]].append(row)
    return out


def discover(stamp):
    by_family = defaultdict(dict)
    audit = {}

    def fmt(x):
        return datetime.fromtimestamp(x, timezone.utc).isoformat(timespec="seconds")

    for tag in ("sports", "crypto-prices", "weather", "tweets-markets"):
        query = {
            "closed": "false",
            "limit": 100,
            "tag_slug": tag,
            "end_date_min": fmt(stamp - 4 * 3600),
            "end_date_max": fmt(
                stamp + (7 * 86400 if tag == "tweets-markets" else 26 * 3600)
            ),
            "order": "endDate",
            "ascending": "true",
        }
        pages = 0
        for _ in range(4):
            block = fetch(
                "https://gamma-api.polymarket.com/events/keyset?" + urlencode(query)
            )
            pages += 1
            for e in block["events"]:
                for raw in e.get("markets", []):
                    for m in bindings(e, raw):
                        dt = m["scheduled_ms"] / 1000 - stamp
                        if (
                            m["kind"] == "xtracker"
                            and not m["count_start_ms"]
                            <= stamp * 1000
                            <= m["end_ms"] + 900000
                        ):
                            continue
                        if m["kind"] == "openliga" and not -10800 <= dt <= 120:
                            continue
                        if m["kind"] == "sports" and not -4 * 3600 <= dt <= 1800:
                            continue
                        if m["kind"] == "binance" and not -90 <= dt <= 1800:
                            continue
                        if m["kind"] == "metar" and not -600 <= dt <= 26 * 3600:
                            continue
                        by_family[m["family"]][(m["condition_id"], m["source"])] = m
            time.sleep(2.05)
            cursor = block.get("next_cursor")
            if not cursor:
                break
            query["after_cursor"] = cursor
        audit[tag] = {"pages": pages, "truncated": bool(cursor)}
    # The general crypto feed is heavily populated by short windows. Request the
    # exact dated strike events as well, regardless of their place in those pages.
    close = datetime.fromtimestamp(stamp, timezone.utc).replace(
        hour=17, minute=0, second=0, microsecond=0
    )
    if -90 <= close.timestamp() - stamp <= 1800:
        for coin in ("bitcoin", "ethereum", "solana", "xrp", "dogecoin", "bnb"):
            slug = f"{coin}-above-on-{close.strftime('%B').lower()}-{close.day}-{close.year}"
            try:
                e = fetch("https://gamma-api.polymarket.com/events/slug/" + slug)
                for raw in e.get("markets", []):
                    m = binding(e, raw)
                    if m and m["kind"] == "binance":
                        by_family[m["family"]][(m["condition_id"], m["source"])] = m
            except HTTPError as err:
                if err.code != 404:
                    raise
            time.sleep(2.05)
    try:
        e = fetch("https://gamma-api.polymarket.com/events/slug/" + quakes.SLUG)
        for raw in e.get("markets", []):
            m = binding(e, raw)
            if m and m["kind"] == "usgs":
                by_family[m["family"]][(m["condition_id"], m["source"])] = m
    except HTTPError as exc:
        if exc.code != 404:
            raise
    selected = []
    for fam, items in sorted(by_family.items()):
        ranked = sorted(
            items.values(), key=lambda m: (m["scheduled_ms"], m["event"], m["slug"])
        )
        selected.extend(ranked[:40])
        audit[f"family/{fam}"] = {
            "eligible_seen": len(ranked),
            "selected": min(len(ranked), 40),
        }
    return selected, audit


def loop_ws(name, url, on_message, emit, end, subscribe=None, custom_ping=False):
    refused = DATA / (name + ".refused")
    if refused.exists():
        return
    gap_start = ms()
    while time.time() < end:
        confirm = gap_start
        try:
            with connect(
                url,
                create_connection=ReceiptConnection,
                open_timeout=6,
                close_timeout=1,
                ping_interval=None if custom_ping else 15,
                proxy=None,
                max_size=16 << 20,
                user_agent_header=UA,
                max_queue=64,
            ) as ws:
                if subscribe:
                    ws.send(json.dumps(subscribe))
                emit({"t": "segment", "feed": name, "ms": ms(), "gap_since": gap_start})
                confirm = ms()
                next_ping = time.monotonic() + 5
                while time.time() < end:
                    if custom_ping and time.monotonic() >= next_ping:
                        ws.send("PING")
                        next_ping = time.monotonic() + 5
                    try:
                        msg = ws.recv(
                            timeout=min(1, max(0.01, end - time.time())), decode=False
                        )
                    except TimeoutError:
                        if ms() - confirm > 18_000 and (
                            custom_ping or name == "sports"
                        ):
                            raise ConnectionError("silence")
                        continue
                    wall_ns, mono_ns = ws.receipts.get_nowait()
                    stamp = wall_ns // 1_000_000
                    if (
                        stamp < confirm - 50
                        or (custom_ping or name == "sports")
                        and stamp - confirm > 18_000
                    ):
                        raise ConnectionError("clock or connection gap")
                    if msg in (b"ping", b"PING"):
                        ws.send("pong" if msg == b"ping" else "PONG")
                    elif msg not in (b"pong", b"PONG"):
                        on_message(json.loads(msg), stamp)
                    if msg in (b"ping", b"PING", b"pong", b"PONG"):
                        emit({"t": "heartbeat", "feed": name, "ms": stamp})
                    confirm = stamp
        except (WebSocketException, OSError, ValueError, KeyError, TypeError) as exc:
            refused_code = (
                exc.response.status_code if isinstance(exc, InvalidStatus) else None
            )
            gap_start = ms()
            emit(
                {
                    "t": "gap",
                    "feed": name,
                    "ms": gap_start,
                    "uncertain_since": confirm,
                    "reason": type(exc).__name__,
                    "code": refused_code,
                }
            )
            if refused_code in (403, 429, 451):
                persist(refused, {"code": refused_code, "ms": gap_start})
                return
            until(min(end, time.time() + 3))


def run_chunk(markets, audit, seconds, extra=None):
    start = ms()
    folder = DATA / str(start)
    folder.mkdir()
    manifest = {
        "start": start,
        "markets": markets,
        "selection": audit,
        "protocol": "87d334e",
    }
    persist(folder / "manifest.json", manifest)
    end = min(time.time() + seconds, END)
    for lo, hi in PROTECTED:
        if time.time() < lo:
            end = min(end, lo)
    stop = threading.Event()
    tokens = {t: m for m in markets for t in m["tokens"].values()}
    handles = {}
    locks = threading.Lock()

    def emit(row):
        if stop.is_set():
            raise RuntimeError("storage limit")
        stream = row.get("feed") or "source"
        if stream not in {
            "book",
            "sports",
            "binance",
            "metar",
            "openliga",
            "xtracker",
            "usgs",
        }:
            raise ValueError("unknown feed")
        with locks:
            if stream not in handles:
                handles[stream] = gzip.open(
                    folder / (stream + ".jsonl.gz"), "wt", compresslevel=1
                )
            handles[stream].write(
                json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n"
            )

    def book(payload, stamp):
        for e in safe_events(payload, tokens):
            emit({"t": "market", "feed": "book", "ms": stamp, "e": e})

    def score_worker():
        by_game = groups(markets, "game")
        previous = {}
        if not by_game:
            return

        def on(obj, t):
            for f in sports_facts(obj, t, by_game, previous):
                emit(dict(t="fact", feed="sports", ms=t, f=f))

        def status(r):
            if r["t"] in {"gap", "segment"}:
                previous.clear()
            emit(r)

        loop_ws("sports", "wss://sports-api.polymarket.com/ws", on, status, end)

    def candle_worker():
        by_symbol = groups(markets, "symbol")
        previous = {}
        if not by_symbol:
            return
        path = "/".join(s.lower() + "@kline_1m" for s in sorted(by_symbol))

        def clock_sample():
            if (DATA / "binance-clock.refused").exists():
                return None
            try:
                return source_clock.sample()
            except (OSError, ValueError) as exc:
                if isinstance(exc, HTTPError) and exc.code in (403, 429, 451):
                    persist(
                        DATA / "binance-clock.refused", {"ms": ms(), "code": exc.code}
                    )
                return None

        before = clock_sample()
        post_cache = {}

        def on(obj, t):
            for f in candle_facts(obj, t, by_symbol, previous):
                anchor = f["source_ms"]
                if (
                    before
                    and anchor not in post_cache
                    and ms() - before["until_ms"] >= 2050
                ):
                    post_cache[anchor] = clock_sample()
                after = post_cache.get(anchor)
                bounds = source_clock.bracket(anchor, before, after)
                if bounds:
                    f.update(
                        source_time_bounds_ms=bounds,
                        source_timing="binance_clock_bracket",
                        clock_samples=[before, after],
                    )
                emit(dict(t="fact", feed="binance", ms=t, f=f))

        def status(r):
            if r["t"] in {"gap", "segment"}:
                previous.clear()
            emit(r)

        loop_ws(
            "binance",
            "wss://data-stream.binance.vision/stream?streams=" + path,
            on,
            status,
            end,
        )

    def weather_worker():
        by_station = groups(markets, "station")
        if not by_station or (DATA / "metar.refused").exists():
            return
        previous = {}
        first = True
        while time.time() < end:
            sent = ms()
            try:
                raw = fetch(
                    "https://aviationweather.gov/api/data/metar?"
                    + urlencode(
                        {
                            "format": "json",
                            "ids": ",".join(sorted(by_station)),
                            "hours": 26 if first else 2,
                        }
                    )
                )
                received = ms()
                if not isinstance(raw, list):
                    raise ValueError("expected METAR list")
                ordered = sorted(
                    (x for x in raw if type(x.get("obsTime")) is int),
                    key=lambda x: x["obsTime"],
                )
                for obj in ordered:
                    for f in weather_facts(obj, received, by_station, previous):
                        if not first:
                            emit(dict(t="fact", feed="metar", ms=received, f=f))
                emit(
                    {
                        "t": "poll",
                        "feed": "metar",
                        "ms": received,
                        "sent": sent,
                        "reports": len(ordered),
                    }
                )
                first = False
            except (OSError, ValueError, TypeError) as exc:
                code = exc.code if isinstance(exc, HTTPError) else None
                emit(
                    {
                        "t": "gap",
                        "feed": "metar",
                        "ms": ms(),
                        "code": code,
                        "reason": type(exc).__name__,
                    }
                )
                if code in (403, 429, 451):
                    persist(DATA / "metar.refused", {"code": code, "ms": ms()})
                    return
                first = True
                previous.clear()
            until(min(end, time.time() + 60.1))

    futures = []
    if tokens:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [
                pool.submit(
                    loop_ws,
                    "book",
                    WS,
                    book,
                    emit,
                    end,
                    {
                        "type": "market",
                        "assets_ids": sorted(tokens),
                        "custom_feature_enabled": True,
                    },
                    True,
                ),
                pool.submit(score_worker),
                pool.submit(candle_worker),
                pool.submit(weather_worker),
                pool.submit(quakes.record, markets, emit, end),
            ]
            if extra:
                futures.append(pool.submit(extra, markets, emit, end))
            while time.time() < end:
                if not stop.is_set() and (
                    sum(p.stat().st_size for p in folder.glob("*.gz")) > 600_000_000
                    or shutil.disk_usage(DATA).free < 2_000_000_000
                ):
                    stop.set()
                until(min(end, time.time() + 3))
    for f in handles.values():
        f.close()
    persist(
        folder / "done.json",
        {
            "end": ms(),
            "errors": [type(f.exception()).__name__ for f in futures if f.exception()],
        },
    )
    return folder


def local_usage():
    return (
        int(
            subprocess.check_output(["du", "-sk", str(DATA.parent)], text=True).split()[
                0
            ]
        )
        * 1024
    )


def watch():
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while time.time() < END:
            now = time.time()
            wait_end = next((hi for lo, hi in PROTECTED if lo - 120 <= now < hi), None)
            if wait_end:
                until(wait_end)
                continue
            if local_usage() > 18_500_000_000:
                persist(
                    DATA / "worker-status.json", {"state": "disk_guard", "at": ms()}
                )
                until(min(END, time.time() + 300))
                continue
            try:
                if (DATA / "gamma.refused").exists():
                    return
                markets, audit = discover(now)
                persist(
                    DATA / "worker-status.json",
                    {
                        "state": "recording" if markets else "no_targets",
                        "at": ms(),
                        "markets": len(markets),
                        "families": {
                            k: len(v) for k, v in groups(markets, "family").items()
                        },
                        "selection": audit,
                    },
                )
                if markets:
                    from latency.sources.extra import record

                    run_chunk(markets, audit, 600, extra=record)
                else:
                    until(min(END, time.time() + 180))
            except (OSError, ValueError, KeyError) as exc:
                code = exc.code if isinstance(exc, HTTPError) else None
                persist(
                    DATA / "worker-status.json",
                    {
                        "state": "error",
                        "at": ms(),
                        "reason": type(exc).__name__,
                        "code": code,
                    },
                )
                if code in (403, 429, 451):
                    persist(DATA / "gamma.refused", {"ms": ms(), "code": code})
                    return
                until(min(END, time.time() + 60))


def arm(module="latency.sources.watcher", suffix="watcher", args=("watch",)):
    label = LABEL if suffix == "watcher" else LABEL + "." + suffix
    DATA.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    if (
        subprocess.run(
            ["launchctl", "print", domain + "/" + label], capture_output=True
        ).returncode
        == 0
    ):
        return
    path = DATA / f"{suffix}.plist"
    path.write_bytes(
        plistlib.dumps(
            {
                "Label": label,
                "ProgramArguments": [
                    sys.executable,
                    "-m",
                    module,
                    *args,
                ],
                "WorkingDirectory": str(ROOT),
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},
                "ThrottleInterval": 30,
                "Umask": 0o077,
                "EnvironmentVariables": {
                    "GIT_TERMINAL_PROMPT": "0",
                    "PATH": os.environ["PATH"],
                },
                "StandardErrorPath": str(DATA / f"{suffix}.err"),
                "StandardOutPath": str(DATA / f"{suffix}.out"),
            }
        )
    )
    subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["watch"]:
        watch()
    elif sys.argv[1:] == ["arm"]:
        arm()
        arm("latency.sources.daily", "daily", ())
    else:
        raise SystemExit("usage: python -m latency.sources.watcher {watch,arm}")
