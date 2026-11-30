"""Public schedule and launchd supervisor for the frozen NHL forward study."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import fcntl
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

from latency.market_capture import gamma_pair, is_open
from latency.sources.bindings import instant
from latency.sources.watcher import PROTECTED, fetch, local_usage, ms, persist
from latency.nhl.capture import gamma_winner, load, record
from pmlab.fees import market_rate

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "latency/data/nhl"
LABEL = "lab.polymarket.nhl-forward"
FIRST = instant("2026-12-01T00:00:00Z")
WARMUP = "nhl-ott-nsh-2026-11-30"
GAMMA = "https://gamma-api.polymarket.com"
PRE = 1_800_000


def select(event, row):
    slug = event.get("slug", "")
    if (
        not slug.startswith("nhl-")
        or not event.get("gameId")
        or row.get("sportsMarketType") != "moneyline"
        or not is_open(row)
        or not is_open(event)
    ):
        return
    start = instant(row.get("gameStartTime") or event["startTime"])
    if start < FIRST and slug != WARMUP:
        return
    tokens = gamma_pair(row)
    if (
        len(tokens) != 2
        or len(set(tokens.values())) != 2
        or not all(t.isdecimal() for t in tokens.values())
    ):
        raise ValueError("invalid binary moneyline")
    return dict(
        event=slug,
        game_id=str(event["gameId"]),
        market_id=str(row["id"]),
        condition_id=row["conditionId"],
        question=row["question"],
        tokens=tokens,
        start_ms=start,
        qualifying=start >= FIRST,
        delay_s=row.get("secondsDelay"),
        fee_rate=market_rate(row),
    )


def discover(now):
    def fmt(t):
        return datetime.fromtimestamp(t / 1000, UTC).isoformat(timespec="seconds")

    found = {}
    offset = 0
    while True:
        args = dict(
            tag_slug="nhl",
            closed="false",
            limit=100,
            offset=offset,
            order="endDate",
            ascending="true",
            end_date_min=fmt(now - 12 * 3_600_000),
            end_date_max=fmt(now + 86_400_000),
        )
        events = fetch(GAMMA + "/events?" + urlencode(args))
        if not isinstance(events, list):
            raise ValueError("invalid schedule")
        for event in events:
            for raw in event["markets"]:
                market = select(event, raw)
                if (
                    market
                    and now - 12 * 3_600_000 <= market["start_ms"] <= now + 86_400_000
                ):
                    found[market["market_id"]] = market
        if len(events) < 100:
            return found
        offset += 100
        time.sleep(1)


def start_job():
    DATA.mkdir(parents=True, exist_ok=True)
    domain = "gui/" + str(os.getuid())
    if (
        subprocess.run(
            ["/bin/launchctl", "print", domain + "/" + LABEL], capture_output=True
        ).returncode
        == 0
    ):
        return
    path = DATA / "service.plist"
    path.write_bytes(
        plistlib.dumps(
            dict(
                Label=LABEL,
                WorkingDirectory=str(ROOT),
                ProgramArguments=[sys.executable, "-m", "latency.nhl.service", "watch"],
                RunAtLoad=True,
                KeepAlive={"SuccessfulExit": False},
                ThrottleInterval=30,
                Umask=0o077,
                StandardOutPath=str(DATA / "service.out"),
                StandardErrorPath=str(DATA / "service.err"),
            )
        )
    )
    subprocess.run(["/bin/launchctl", "bootstrap", domain, str(path)], check=True)


class Supervisor:
    def __init__(self, data=DATA):
        self.data = data
        self.games = data / "games"
        self.games.mkdir(parents=True, exist_ok=True)
        self.known = {p.parent.name: load(p) for p in self.games.glob("*/market.json")}
        self.stops = {}
        self.futures = {}
        self.pool = ThreadPoolExecutor(max_workers=40)
        self.next_schedule = self.next_disk = self.next_settle = self.next_replay = 0
        self.disk_ok = True
        self.rate_lock = threading.Lock()
        self.error = None
        self.scoring_proc = None
        self.settle_queue = []

    def limited(self, code):
        with self.rate_lock:
            path = self.data / "rate.json"
            old = load(path, {})
            if old.get("refused") or old.get("until_ms", 0) > ms():
                return
            multiplier = old.get("multiplier", 1) * 2 if code == 429 else 1
            persist(
                path,
                dict(
                    code=code,
                    until_ms=ms() + max(60_000, multiplier * 30_000),
                    multiplier=multiplier,
                    refused=code in (403, 451),
                ),
            )

    def http_failed(self, exc):
        self.error = type(exc).__name__
        if isinstance(exc, HTTPError) and exc.code in (403, 429, 451):
            self.limited(exc.code)

    def refresh(self, now):
        for key, market in discover(now).items():
            folder = self.games / key
            folder.mkdir(exist_ok=True)
            if (folder / "progress.json").exists():
                # Pin outcomes, receive-clock start and canonical order once observation begins.
                continue
            if market != self.known.get(key):
                persist(folder / "market.json", market)
            self.known[key] = market
        self.error = None

    def run(self):
        while True:
            self.tick()
            time.sleep(1)

    def tick(self):
        now = ms()
        # A protected macro window preempts both network polling and disk-heavy replay.
        protected = any((lo - 120) * 1000 <= now < hi * 1000 for lo, hi in PROTECTED)
        rate = load(self.data / "rate.json", {})
        paused = rate.get("refused") or now < rate.get("until_ms", 0)
        multiplier = rate.get("multiplier", 1)
        if now >= self.next_disk:
            self.disk_ok = (
                local_usage() < 18_500_000_000
                and shutil.disk_usage(self.data).free > 2_000_000_000
            )
            self.next_disk = now + (20_000 if self.futures else 60_000)
        manual = (self.data / "STOP").exists()
        blocked = protected or paused or not self.disk_ok or manual
        if not blocked and now >= self.next_schedule:
            try:
                self.refresh(now)
            except (ValueError, OSError) as exc:
                self.http_failed(exc)
            self.next_schedule = now + (60_000 if self.error else 600_000) * multiplier
            rate = load(self.data / "rate.json", {})
            paused = rate.get("refused") or now < rate.get("until_ms", 0)
            blocked = blocked or paused
        for key, future in list(self.futures.items()):
            if future.done():
                del self.futures[key]
                del self.stops[key]
                # An unexpected coding or I/O error must be visible to launchd.
                future.result()
        decisions = load(self.data / "decision.json", {})
        limited = (
            decisions.get("stop")
            or decisions.get("filled", 0) >= 150
            or decisions.get("net_usd", 0) <= -150
            or decisions.get("games", 0) >= 40
        )
        if limited and not (self.data / "stage-stop.json").exists():
            persist(self.data / "stage-stop.json", dict(at_ms=now, decision=decisions))
        limited = (self.data / "stage-stop.json").exists()
        if blocked:
            for stop in self.stops.values():
                stop.set()

        progress = {k: load(self.games / k / "progress.json", {}) for k in self.known}
        resolved = {
            k for k in self.known if (self.games / k / "resolution.json").exists()
        }
        enrolled = {
            v["game_id"]
            for k, v in self.known.items()
            if v["qualifying"] and (progress[k] or k in self.futures)
        }
        upcoming = []
        qualifying_starts = []
        for k, v in sorted(
            self.known.items(), key=lambda item: (item[1]["start_ms"], item[0])
        ):
            if k in resolved:
                continue
            folder = self.games / k
            start = v["start_ms"] - PRE
            already = bool(progress[k]) or k in self.futures
            if not already and (
                limited
                or v["qualifying"]
                and v["game_id"] not in enrolled
                and len(enrolled) >= 40
            ):
                continue
            if start > now:
                upcoming.append(start)
                if v["qualifying"]:
                    qualifying_starts.append(start)
            elif not blocked and k not in self.futures:
                # The paper scorer reads only qualifying tapes. Pre-period data remain separate.
                stop = self.stops[k] = threading.Event()
                self.futures[k] = self.pool.submit(
                    record, v, folder, stop, self.limited
                )
                if v["qualifying"]:
                    enrolled.add(v["game_id"])

        if not blocked and now >= self.next_settle:
            # One GET per tick; WS resolution is primary. Confirm with Gamma if a WS resolution was missed.
            if not self.settle_queue:
                self.settle_queue = [
                    k
                    for k in self.futures
                    if now >= self.known[k]["start_ms"] + 3_600_000
                ]
            if self.settle_queue:
                k = self.settle_queue.pop()
                v = self.known[k]
                try:
                    raw = fetch(GAMMA + "/markets/" + k)
                    if winner := gamma_winner(raw, v):
                        p = self.games / k / "gamma-resolution.json"
                        if not p.exists():
                            persist(
                                p,
                                dict(
                                    received_ns=time.time_ns(), winning_asset_id=winner
                                ),
                            )
                except (OSError, ValueError) as exc:
                    self.http_failed(exc)
            self.next_settle = (
                now + (2_000 if self.settle_queue else 180_000) * multiplier
            )

        scoring = self.scoring_proc is not None and self.scoring_proc.poll() is None
        if blocked and scoring:
            self.scoring_proc.terminate()
        if (
            not blocked
            and not scoring
            and enrolled
            and now >= self.next_replay
            and (Path(__file__).parent / "replay.py").exists()
        ):
            self.scoring_proc = subprocess.Popen(
                [sys.executable, "-m", "latency.nhl.replay", "--watch"], cwd=ROOT
            )
            self.next_replay = now + 60_000

        state = (
            "stopped"
            if manual or rate.get("refused")
            else "protected"
            if protected
            else "disk_guard"
            if not self.disk_ok
            else "rate_limited"
            if paused
            else "recording"
            if self.futures
            else "stopped"
            if limited or len(enrolled) >= 40
            else "schedule_error"
            if self.error
            else "waiting"
        )
        persist(
            self.data / "status.json",
            dict(
                state=state,
                checked_ms=now,
                scheduled=len(set(self.known) - resolved),
                active=len(self.futures),
                next_capture_ms=min(upcoming, default=0),
                next_qualifying_capture_ms=min(qualifying_starts, default=0),
                frames=sum(p.get("frames", 0) for p in progress.values()),
                gaps=sum(p.get("gaps", 0) for p in progress.values()),
                completed=len(resolved),
                enrolled=len(enrolled),
                counted_completed=sum(self.known[k]["qualifying"] for k in resolved),
                schedule_error=self.error,
                qualifying_scheduled=sum(
                    v["qualifying"] and k not in resolved for k, v in self.known.items()
                ),
                no_new_entries=limited or len(enrolled) >= 40,
                last_score_ms=decisions.get("checked_ms"),
            ),
        )


def main():
    if sys.argv[1:] == ["arm"]:
        start_job()
    elif sys.argv[1:] == ["watch"]:
        DATA.mkdir(parents=True, exist_ok=True)
        with (DATA / "service.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            Supervisor().run()
    elif sys.argv[1:] == ["status"]:
        print(json.dumps(load(DATA / "status.json", {}), ensure_ascii=False))
    else:
        raise SystemExit("usage: python -m latency.nhl.service {arm,watch,status}")


if __name__ == "__main__":
    main()
