"""Public feeds for forward paper tests. Run as a user-level macOS service."""

from __future__ import annotations
import argparse
import asyncio
from collections import Counter, deque
from contextlib import ExitStack
import fcntl
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import plistlib
from queue import Queue, Full
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
from websockets.sync.client import connect
from latency.disk_policy import RECORDER_STOP
from latency.market_capture import ReceiptConnection, WS, safe_events
from latency.sources.watcher import PROTECTED
from latency.forward_paper import ticket_closure
from latency.forward_paper.binance_clock import (
    Calibration,
    TRANSPORT,
    sample as clock_sample,
)
from latency.forward_paper.books import Books
from latency.forward_paper.btc import BtcEngine, decision_delay
from latency.forward_paper.engine import Engine
from latency.forward_paper.minute_io import open_minute
from latency.forward_paper.rules import CLOSED_TICKET_LEADS, RuleGate, VERSION
from latency.forward_paper.report import report_loop
from latency.forward_paper.universe import discover, GAMMA

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "latency/data/forward-paper"
LABEL = "lab.polymarket.forward-paper"
UA = "market-observation/1.0"
BIN = "wss://data-stream.binance.vision"
MINUTE_CODECS = ("gzip6", "zstd12")


def ms():
    return time.time_ns() // 1_000_000


def save(path, value):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False))
    tmp.replace(path)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def allow_research_traffic():
    now = time.time()
    if any(lo - 35 <= now < hi + 3 for lo, hi in PROTECTED):
        raise RuntimeError("reserved macro capture interval")


def guarded_request(url, payload=None):
    allow_research_traffic()
    host = urlsplit(url).hostname
    if host not in {"gamma-api.polymarket.com", "clob.polymarket.com"} or (
        payload is not None and url != "https://clob.polymarket.com/books"
    ):
        raise ValueError("unexpected research route")
    refusal = DATA / (host + ".refused")
    if refusal.exists():
        raise RuntimeError("host refused public access")
    req = Request(
        url,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "User-Agent": UA,
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip",
            "Accept": "application/json",
        },
    )
    try:
        allow_research_traffic()
        with build_opener(NoRedirect).open(req, timeout=8) as reply:
            b = reply.read(48000001)
            if len(b) > 48000000:
                raise ValueError("response size")
            return json.loads(
                gzip.decompress(b)
                if reply.headers.get("Content-Encoding") == "gzip"
                else b
            )
    except HTTPError as exc:
        if exc.code in (403, 429, 451):
            save(refusal, {"status": exc.code, "ts_ms": ms()})
        if exc.code == 404 and "/events/slug/" in url:
            return None
        raise


def configured_codec():
    try:
        codec = (DATA / "minute-codec").read_text().strip()
    except FileNotFoundError:
        return "gzip6"
    if codec not in MINUTE_CODECS:
        raise ValueError(f"unknown minute codec: {codec!r}")
    return codec


def set_codec(codec):
    if codec not in MINUTE_CODECS:
        raise ValueError(f"unknown minute codec: {codec!r}")
    DATA.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DATA) as temp:
        preference = Path(temp) / "minute-codec"
        preference.write_text(codec + "\n")
        preference.replace(DATA / "minute-codec")


class Journal:
    def __init__(self):
        self.q = Queue(8192)
        self.session = ms()
        self.codec = configured_codec()
        self.error = None
        self.thread = threading.Thread(target=self.write, daemon=True)
        self.thread.start()

    def emit(self, row):
        if self.error:
            raise RuntimeError("recording writer failed") from self.error
        try:
            self.q.put_nowait(row)
        except Full:
            raise RuntimeError("recording writer backlog") from None

    def write(self):
        slot = None
        try:
            with ExitStack() as outputs:
                while (r := self.q.get()) is not None:
                    minute = int(r.get("ts_ms", r.get("t_d", ms()))) // 60000
                    if slot != minute:
                        outputs.close()
                        f = outputs.enter_context(
                            open_minute(DATA / "raw", minute, self.session, self.codec)
                        )
                        slot = minute
                    f.write(
                        json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n"
                    )
        except BaseException as ex:
            self.error = ex

    def close(self):
        while self.thread.is_alive():
            try:
                self.q.put(None, timeout=0.2)
                break
            except Full:
                pass
        self.thread.join()
        if self.error:
            raise RuntimeError("recording writer failed") from self.error


def rest_books(tokens):
    rows = guarded_request(
        "https://clob.polymarket.com/books", [{"token_id": t} for t in tokens]
    )
    stamp = ms()
    out = {}
    for row in rows:
        token = row["asset_id"]
        if token not in tokens or token in out:
            raise ValueError("wrong public book")
        from decimal import Decimal

        b = {
            k: [
                [v["price"], v["size"]]
                for v in sorted(
                    row[k], key=lambda x: Decimal(x["price"]), reverse=k == "bids"
                )
                if Decimal(v["size"]) > 0
            ]
            for k in ("bids", "asks")
        }
        b.update(
            received_ms=stamp,
            min_order_size=row.get("min_order_size"),
            exchange_ts=row.get("timestamp"),
            condition_id=row.get("market"),
        )
        out[token] = b
    return stamp, out


class Run:
    def __init__(self):
        self.j = Journal()
        self.state = {1: {}, 2: {}, 3: {}}
        self.coverage = {}
        self.count = Counter()
        self.minima = {}
        self.calibration = Calibration(DATA / "binance-clock-history.json", ms())
        self.rtt = deque()
        self.compute = deque()
        self.books = Books()
        self.protected = False
        self.started = ms()
        self.stop = threading.Event()
        self.gaps = {}
        self.status = {}
        self.q = Queue(4096)
        self.tokens = {}
        self.assets = ()
        self.rule_gate = RuleGate(DATA, self.emit)
        self.candidates = deque()
        self.btc = BtcEngine(self.second, self.candidates.append)
        self.engine = Engine(DATA / "decisions.sqlite", self.decision)
        ticket_closure.apply(self.engine.db)

    def emit(self, kind, at=None, **fields):
        self.count[kind] += 1
        self.j.emit(dict(type=kind, ts_ms=at if at is not None else ms(), **fields))

    def decision(self, row):
        # Replayed delivery is deduplicated by the stable decision id in daily reporting.
        self.j.emit(row)
        self.count["decision_" + row.get("status", "unknown")] += 1

    def second(self, row):
        self.emit("second", row["t_d"], **row)

    def btc_offer(self, c):
        m = next(
            (v for v in self.state[1].values() if v["start_ms"] == 1000 * c["t0"]), None
        )
        if not m or not m["eligible"] or not self.rule_gate.allowed(1):
            return
        td = c["t_d"]
        books = self.covered_books_at(m, td)
        for values in (self.compute, self.rtt):
            while values and values[0][0] < td - 86400000:
                values.popleft()
        calc = max(0, time.time_ns() / 1e6 - td)
        delay = decision_delay(
            [x[1] for x in self.compute] or [calc], [x[1] for x in self.rtt]
        )
        self.compute.append((td, calc))
        c["compute_ms"] = calc
        if delay and not self.coverage.get(1, {}).get("error"):
            self.engine.offer(self.staged(m, td), books, td, candidate=c, delta_s=delay)
        else:
            self.emit("candidate_unmeasurable", td, candidate=c, reason="clock_or_book")

    def staged(self, m, td):
        day0 = self.rule_gate.dates(m["lead"]).get("day0_ms")
        return {
            **m,
            "study_period": f"formal-{day0}" if day0 and td >= day0 else "preliminary",
        }

    def books_at(self, m, target):
        pair = self.books.pair(m, target)
        if pair:
            for token, b in pair.items():
                known = self.minima.get(token)
                if known and known[0] <= target:
                    b["min_order_size"] = known[1]
        return pair

    def covered_books_at(self, m, target):
        if self.books.confirmed <= target or "market" in self.gaps:
            return
        # When local receipt times tie to the millisecond, the frame may have
        # arrived after the trigger. Use the depth only if both bounds agree.
        earlier = self.books_at(m, target - 1)
        observed = self.books_at(m, target)
        return observed if observed and earlier == observed else None

    def sync_tokens(self):
        now = ms()
        rows = [
            m
            for group in self.state.values()
            for m in group.values()
            if m["eligible"] and m["end_ms"] > now
        ]
        selected = {t: m for m in rows for t in m["tokens"].values()}
        self.books.reset_tokens(self.tokens.keys() ^ selected.keys())
        self.tokens = selected
        self.assets = tuple(
            sorted(
                {
                    m["asset"]
                    for m in rows
                    if m["lead"] == 3
                    and m["asset"]
                    and m["asset"] != "BTC"
                    and m["end_ms"] - 3600000 - 60000 <= now
                }
            )
        )

    async def discovery(self, lead):
        retry = 3
        while True:
            begin = ms()
            try:
                rows, coverage = await asyncio.to_thread(
                    discover, lead, begin, guarded_request
                )
                for m in rows:
                    self.rule_gate.check(m, ms())
                self.state[lead] = {m["condition_id"]: m for m in rows}
                self.coverage[lead] = dict(
                    markets=len(rows),
                    eligible=sum(m["eligible"] for m in rows),
                    seen_ms=ms(),
                    **coverage,
                )
                self.emit("universe", lead=lead, markets=rows, coverage=coverage)
                self.sync_tokens()
            except Exception as ex:
                self.coverage.setdefault(lead, {})["error"] = type(ex).__name__
                self.emit("discovery_error", lead=lead, reason=type(ex).__name__)
                await asyncio.sleep(retry)
                retry = min(300, retry * 2)
                continue
            retry = 3
            interval = 300000 if lead == 1 else 3600000
            await asyncio.sleep(max(2, (interval - ms() % interval) / 1000))

    async def day_windows(self):
        while True:
            n = ms()
            day = (n // 86400000) * 86400
            if not (DATA / f"btc-day-{day}.json").exists():
                found = []
                missing = []
                for sec in range(day, day + 86400, 300):
                    slug = f"btc-updown-5m-{sec}"
                    try:
                        e = await asyncio.to_thread(
                            guarded_request, GAMMA + "/events/slug/" + slug
                        )
                        if e and e["slug"] == slug:
                            m = e["markets"][0]
                            self.emit(
                                "daily_window",
                                lead=1,
                                slug=slug,
                                condition_id=m["conditionId"],
                                tokens=m.get("clobTokenIds"),
                                fee=m.get("feeSchedule"),
                                fee_type=m.get("feeType"),
                                delay=m.get("secondsDelay"),
                                event_metadata={
                                    k: (e.get("eventMetadata") or {}).get(k)
                                    for k in ("priceToBeat", "finalPrice")
                                },
                            )
                            found.append(slug)
                        else:
                            missing.append(slug)
                    except Exception as ex:
                        self.emit(
                            "discovery_error",
                            lead=1,
                            slug=slug,
                            reason=type(ex).__name__,
                        )
                        break
                    await asyncio.sleep(2)
                if len(found) + len(missing) == 288:
                    save(
                        DATA / f"btc-day-{day}.json",
                        {"found": found, "missing": missing, "completed_ms": ms()},
                    )
            await asyncio.sleep(600)

    def socket_thread(self, kind):
        refusal = DATA / (kind + ".refused")
        while not self.stop.is_set() and not refusal.exists():
            try:
                if (
                    kind == "market"
                    and not self.tokens
                    or kind == "other_binance"
                    and not self.assets
                ):
                    self.stop.wait(1)
                    continue
                assets = self.assets
                url = (
                    WS
                    if kind == "market"
                    else BIN + "/ws/btcusdt@trade"
                    if kind == "binance"
                    else BIN
                    + "/stream?streams="
                    + "/".join(x.lower() + "usdt@kline_1s" for x in assets)
                )
                allow_research_traffic()
                with connect(
                    url,
                    proxy=None,
                    open_timeout=5,
                    close_timeout=0.5,
                    ping_interval=20,
                    user_agent_header=UA,
                    create_connection=ReceiptConnection,
                    max_size=16 << 20,
                    max_queue=128,
                ) as ws:
                    subscribed = {}
                    next_ping = 0
                    self.q.put(("connected", ms(), kind), timeout=1)
                    while not self.stop.is_set():
                        if kind == "other_binance" and self.assets != assets:
                            break
                        if kind == "market":
                            desired = self.tokens
                            if desired.keys() != subscribed.keys():
                                add = set(desired) - set(subscribed)
                                remove = set(subscribed) - set(desired)
                                if remove:
                                    ws.send(
                                        json.dumps(
                                            {
                                                "operation": "unsubscribe",
                                                "assets_ids": sorted(remove),
                                            }
                                        )
                                    )
                                if add:
                                    ws.send(
                                        json.dumps(
                                            {
                                                "operation": "subscribe",
                                                "assets_ids": sorted(add),
                                                "custom_feature_enabled": True,
                                            }
                                            if subscribed
                                            else {
                                                "type": "market",
                                                "assets_ids": sorted(add),
                                                "custom_feature_enabled": True,
                                            }
                                        )
                                    )
                                subscribed = desired
                            if time.monotonic() > next_ping:
                                ws.send("PING")
                                next_ping = time.monotonic() + 7
                        try:
                            raw = ws.recv(timeout=0.25)
                        except TimeoutError:
                            continue
                        stamp = ws.receipts.get_nowait()[0] // 1_000_000
                        if raw in ("PONG", "PING"):
                            if raw == "PING":
                                ws.send("PONG")
                            self.q.put(("pong", stamp, kind), timeout=1)
                            continue
                        data = json.loads(raw)
                        if kind == "market":
                            data = list(safe_events(data, subscribed))
                        elif kind == "binance":
                            if data.get("e") != "trade" or data.get("s") != "BTCUSDT":
                                raise ValueError("wrong trade")
                            data = {k: data[k] for k in ("t", "T", "p", "q")}
                        else:
                            k = data["data"]["k"]
                            data = {
                                "s": k["s"],
                                "t": k["t"],
                                "T": k["T"],
                                "c": k["c"],
                                "x": k["x"],
                            }
                        self.q.put((kind, stamp, data), timeout=1)
            except Exception as ex:
                code = getattr(getattr(ex, "response", None), "status_code", None)
                if code in (403, 429, 451):
                    save(refusal, {"ts_ms": ms(), "status": code})
                self.q.put(("disconnected", ms(), (kind, type(ex).__name__)))
                self.stop.wait(3)

    async def stream(self):
        threads = [
            threading.Thread(target=self.socket_thread, args=(k,), daemon=True)
            for k in ("market", "binance", "other_binance")
        ]
        for t in threads:
            t.start()
        try:
            while True:
                for _ in range(300):
                    if self.q.empty():
                        break
                    kind, ts, data = self.q.get_nowait()
                    if kind == "disconnected":
                        feed, reason = data
                        if feed == "binance":
                            self.btc.reset()
                        if feed == "market":
                            self.books.clear()
                        self.gaps[feed] = self.status.get(feed, self.started)
                        self.emit(
                            "disconnect",
                            ts,
                            feed=feed,
                            since_ms=self.gaps[feed],
                            reason=reason,
                        )
                    elif kind == "connected":
                        if data == "market":
                            self.books.clear()
                        self.emit("connect", ts, feed=data)
                        if data in self.gaps:
                            self.emit(
                                "gap",
                                ts,
                                feed=data,
                                start_ms=self.gaps.pop(data),
                                end_ms=ts,
                            )
                    elif kind == "pong":
                        if data == "market":
                            self.books.confirmed = max(self.books.confirmed, ts)
                        self.status[data] = ts
                    else:
                        self.status[kind] = ts
                        self.emit(kind, ts, data=data)
                        if kind == "market":
                            self.books.frame(ts, data)
                        elif kind == "binance":
                            state = self.btc.trade(data["T"], data["t"], data["p"], ts)
                            if state != "accepted":
                                self.emit("binance_" + state, ts, trade_id=data["t"])
                if self.q.empty():
                    n = ms()
                    offset = self.calibration.at(n)
                    self.btc.timer(n, offset[1] if offset is not None else None)
                    while self.candidates and (
                        self.candidates[0]["t_d"] < self.books.confirmed
                        or self.candidates[0]["t_d"] <= n - 1500
                    ):
                        self.btc_offer(self.candidates.popleft())
                    watermark = max(n - 9000, min(self.books.confirmed - 1, n))
                    self.engine.settle_due(watermark, self.covered_books_at)
                await asyncio.sleep(0.005)
        finally:
            self.stop.set()

    async def polls(self, lead):
        cadence = 5 if lead == 3 else 60
        while True:
            await asyncio.sleep(max(0.02, cadence - time.time() % cadence))
            self.sync_tokens()
            now = ms()
            if lead == 1:
                rows = [
                    m
                    for m in self.state[1].values()
                    if m["end_ms"] > now
                    and any(t not in self.minima for t in m["tokens"].values())
                ]
            elif lead == 2:
                rows = [
                    m
                    for m in self.state[2].values()
                    if m["start_ms"] - 21600000 <= now <= m["start_ms"] - 300000
                ]
            else:
                rows = [
                    m
                    for m in self.state[3].values()
                    if m["end_ms"] - 3600000 <= now < m["end_ms"]
                ]
            if self.coverage.get(lead, {}).get("error") or not self.rule_gate.allowed(
                lead
            ):
                continue
            rows = [m for m in rows if m["eligible"]]
            for index in range(0, len(rows), 150):
                batch = rows[index : index + 150]
                try:
                    td, books = await asyncio.to_thread(
                        rest_books, [t for m in batch for t in m["tokens"].values()]
                    )
                    self.emit("poll", td, lead=lead, books=books)
                    for m in batch:
                        pair = {
                            t: books[t]
                            for t in m["tokens"].values()
                            if t in books
                            and books[t]["condition_id"] == m["condition_id"]
                        }
                        for t, b in pair.items():
                            if b.get("min_order_size") and (
                                t not in self.minima
                                or self.minima[t][1] != b["min_order_size"]
                            ):
                                self.minima[t] = (td, b["min_order_size"])
                        if len(pair) != 2:
                            self.emit(
                                "missing_poll_book",
                                td,
                                lead=lead,
                                cid=m["condition_id"],
                            )
                        elif lead not in (1, ticket_closure.LEAD):
                            target = self.engine.offer(
                                self.staged(m, td), pair, td, delta_s=2.0
                            )
                            if target:
                                asyncio.create_task(self.execution_snapshot(m, target))
                except Exception as ex:
                    self.emit("poll_error", lead=lead, reason=type(ex).__name__)

    async def execution_snapshot(self, m, target):
        await asyncio.sleep(max(0, (target - ms()) / 1000))
        try:
            at, books = await asyncio.to_thread(rest_books, list(m["tokens"].values()))
            self.emit(
                "execution_poll",
                at,
                market=m["condition_id"],
                target_ms=target,
                books=books,
            )
        except Exception as ex:
            self.emit(
                "execution_poll_error",
                market=m["condition_id"],
                reason=type(ex).__name__,
            )

    async def clocks(self):
        if self.calibration.restore_error:
            self.emit("clock_history_unreadable", reason=self.calibration.restore_error)
        while True:
            measurements = []
            try:
                marker = DATA / "binance-clock.refused"
                if not marker.exists():
                    for _ in range(5):
                        allow_research_traffic()
                        s = await asyncio.to_thread(clock_sample)
                        if s:
                            measurements.append(s)
                        await asyncio.sleep(2)
                q = self.calibration.record(measurements, ms())
                half_width = (q["until_ms"] - q["from_ms"]) / 2 if q else None
                self.emit(
                    "clock",
                    measurements=measurements,
                    offset=self.calibration.offset,
                    transport=TRANSPORT,
                    fastest_half_width_ms=half_width,
                    uncertainty_over_timer_grace=(half_width > 250) if q else None,
                )
            except HTTPError as ex:
                if ex.code in (403, 429, 451):
                    save(marker, {"status": ex.code, "ts_ms": ms()})
                self.emit("clock_error", reason=type(ex).__name__)
            except Exception as ex:
                self.emit("clock_error", reason=type(ex).__name__)
            await asyncio.sleep(600)

    async def latency(self):
        def ping():
            conn = http.client.HTTPSConnection("clob.polymarket.com", timeout=4)
            try:
                for _ in range(2):
                    start = time.perf_counter_ns()
                    allow_research_traffic()
                    conn.request(
                        "GET",
                        "/time",
                        headers={"User-Agent": UA, "Cache-Control": "no-cache"},
                    )
                    r = conn.getresponse()
                    if r.status in (403, 429, 451):
                        save(
                            DATA / "clob.polymarket.com.refused",
                            {"status": r.status, "ts_ms": ms()},
                        )
                    if r.status != 200:
                        raise ValueError("time endpoint unavailable")
                    int(r.read(128))
                return (time.perf_counter_ns() - start) / 1e6
            finally:
                conn.close()

        while True:
            try:
                if not (DATA / "clob.polymarket.com.refused").exists():
                    r = await asyncio.to_thread(ping)
                    self.rtt.append((ms(), r))
                    self.emit("clob_rtt", rtt_ms=r)
            except Exception as ex:
                self.emit("rtt_error", reason=type(ex).__name__)
            await asyncio.sleep(600)

    async def monitor(self):
        while True:
            now = time.time()
            used = await asyncio.to_thread(disk_bytes)
            fs = __import__("shutil").disk_usage(DATA)
            save(
                DATA / "status.json",
                dict(
                    state="recording",
                    at=ms(),
                    started=self.started,
                    minute_codec=self.j.codec,
                    feeds=self.status,
                    counters=dict(self.count),
                    closed_ticket_leads=sorted(
                        CLOSED_TICKET_LEADS | {ticket_closure.LEAD}
                    ),
                    universe=self.coverage,
                    subscribed=len(self.tokens),
                    total_disk=used,
                    unclosed_gaps=self.gaps,
                    queue=self.q.qsize(),
                ),
            )
            save(DATA / "last-session.json", {"at": ms()})
            if self.j.error:
                raise RuntimeError("raw journal writer failed")
            if used > RECORDER_STOP or fs.free < 1_000_000_000:
                return "disk"
            if any(lo - 35 <= now < hi + 3 for lo, hi in PROTECTED):
                return "protected"
            if self.stop.is_set():
                return "shutdown"
            await asyncio.sleep(8)

    async def run(self):
        self.emit(
            "startup",
            code=hashes(),
            file_version=VERSION,
            day0=None,
            minute_codec=self.j.codec,
        )
        code = hashes()
        for lead in (1, 2, 3):
            dates = self.rule_gate.dates(lead)
            self.emit(
                "header",
                lead=lead,
                file_version=VERSION,
                producer="live",
                started_ms=self.started,
                approved_ms=dates.get("approved_ms"),
                registered_ms=dates.get("registered_ms"),
                stats_sha256=code["pmlab/stats.py"],
                fair_sha256=code["pmlab/fair.py"],
                verdict_sha256=code["tools/forward_verdict/verdict.py"],
            )
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, self.stop.set)
        tasks = [
            asyncio.create_task(c)
            for c in (
                self.stream(),
                self.clocks(),
                self.latency(),
                self.day_windows(),
                *(self.discovery(n) for n in (1, 3)),
                self.polls(3),
                self.monitor(),
                report_loop(DATA, guarded_request, self.j.emit),
            )
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            return next(iter(done)).result()
        finally:
            self.stop.set()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.emit("stop")
            self.j.close()


def hashes():
    paths = [
        "tools/forward_verdict/verdict.py",
        "tools/forward_verdict/paper.py",
        "pmlab/fair.py",
        "pmlab/stats.py",
    ]
    paths.extend(
        str(p.relative_to(ROOT))
        for p in sorted(Path(__file__).parent.glob("*.py"))
        if not p.name.startswith("test_")
    )
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}


def disk_bytes():
    return (
        int(
            subprocess.check_output(["du", "-sk", str(ROOT / "latency/data")]).split()[
                0
            ]
        )
        * 1024
    )


def watch():
    os.umask(0o077)
    (DATA / "raw").mkdir(exist_ok=True, parents=True)
    lock = (DATA / "worker.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    before = ms()
    while True:
        now = time.time()
        end = next((hi for lo, hi in PROTECTED if lo - 35 <= now < hi + 3), None)
        if end:
            save(
                DATA / "status.json",
                dict(state="protected", at=ms(), until=int(end * 1000) + 3000),
            )
            time.sleep(max(1, end + 3 - now))
            continue
        if disk_bytes() > RECORDER_STOP:
            save(DATA / "status.json", dict(state="disk", at=ms()))
            time.sleep(60)
            continue
        run = Run()
        if (DATA / "last-session.json").exists():
            previous = json.loads((DATA / "last-session.json").read_text())
            run.emit(
                "gap",
                start_ms=previous["at"],
                end_ms=ms(),
                feed="process",
                reason="restart_or_protected_window",
            )
        save(DATA / "last-session.json", {"at": before})
        reason = asyncio.run(run.run())
        before = ms()
        save(DATA / "last-session.json", {"at": before, "reason": reason})
        if reason == "shutdown":
            return
        if reason == "disk":
            time.sleep(60)


def arm():
    DATA.mkdir(parents=True, exist_ok=True)
    job = DATA / "forward.plist"
    dom = "gui/" + str(os.getuid())
    if (
        subprocess.run(
            ["launchctl", "print", dom + "/" + LABEL], capture_output=True
        ).returncode
        == 0
    ):
        return
    job.write_bytes(
        plistlib.dumps(
            dict(
                Label=LABEL,
                ProgramArguments=[
                    sys.executable,
                    "-m",
                    "latency.forward_paper.service",
                    "watch",
                ],
                WorkingDirectory=str(ROOT),
                RunAtLoad=True,
                KeepAlive=True,
                ThrottleInterval=30,
                StandardErrorPath=str(DATA / "worker.err"),
                StandardOutPath=str(DATA / "worker.log"),
                ProcessType="Background",
            )
        )
    )
    subprocess.run(["launchctl", "bootstrap", dom, str(job)], check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["arm", "watch", "status", "codec"])
    p.add_argument(
        "codec",
        nargs="?",
        choices=MINUTE_CODECS,
        help="set the minute format for future sessions with the codec action",
    )
    a = p.parse_args()
    if a.codec and a.action != "codec":
        p.error("the codec argument requires the codec action")
    if a.action == "codec":
        if a.codec:
            set_codec(a.codec)
        print(configured_codec())
    elif a.action == "arm":
        arm()
    elif a.action == "watch":
        watch()
    else:
        state = json.loads((DATA / "status.json").read_bytes())
        state["closed_ticket_leads"] = ticket_closure.effective_leads(
            state.get("closed_ticket_leads", []), DATA / "decisions.sqlite"
        )
        print(json.dumps(state, ensure_ascii=False))


if __name__ == "__main__":
    main()
