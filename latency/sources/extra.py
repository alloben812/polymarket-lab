"""Explicitly bound XTracker post-count markets and OpenLigaDB Bundesliga score signals."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import random
import re
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from latency.sources.feeds import fact

DATA = Path(__file__).resolve().parents[1] / "data/sources"
X = "https://xtracker.polymarket.com/api"
OL = "https://api.openligadb.de"
UA = "timing-research/1.0"
REQUEST_TIMEOUT_S = 7
CONTACT_ENV = "SOURCE_RESEARCH_PUBLIC_CONTACT"
EAST = ZoneInfo("America/New_York")


def utc_ms(text):
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        return int(t.timestamp() * 1000) if t.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def now_ms():
    return time.time_ns() // 1_000_000


def norm(text):
    text = unicodedata.normalize("NFC", str(text)).casefold()
    return " ".join(text.split())


def event_key(link):
    url = urlparse(str(link))
    if url.scheme == "https" and url.hostname == "polymarket.com":
        m = re.fullmatch(r"/event/([a-z0-9-]+)/?", url.path)
        if m:
            return m[1]


def bind(e, m, base):
    if set(base["tokens"]) != {"Yes", "No"}:
        return
    rules, q = base["rules"], base["question"]
    x = re.search(
        r"number of times [^\n(]+ \(@([A-Za-z0-9_]{1,15})\), posts on X from "
        r"([A-Za-z]+ \d{1,2}) 12:00 PM ET to ([A-Za-z]+ \d{1,2}), (20\d{2}) 12:00 PM ET\.",
        rules,
    )
    b = re.fullmatch(
        r"Will .+ post (\d+)(?:-(\d+)|(\+)) tweets from (.+) to (.+), (20\d{2})\?", q
    )
    if (
        x
        and b
        and x.groups()[1:] == b.groups()[3:]
        and "figure for posts found at https://xtracker.polymarket.com" in rules
    ):
        if (
            "Deleted posts will count as long as they remain available long enough to be captured by the tracker"
            not in rules
        ):
            return
        try:
            end = datetime.strptime(f"{x[3]} {x[4]} 12", "%B %d %Y %H").replace(
                tzinfo=EAST
            )
            start = datetime.strptime(f"{x[2]} {x[4]} 12", "%B %d %Y %H").replace(
                tzinfo=EAST
            )
            if start >= end:
                start = start.replace(year=start.year - 1)
        except ValueError:
            return
        lo, hi = int(b[1]), int(b[2]) if b[2] else None
        if (hi is not None and hi < lo) or int(end.timestamp() * 1000) != base[
            "end_ms"
        ]:
            return
        return dict(
            base,
            kind="xtracker",
            family="counters",
            independent=False,
            source="XTracker (Polymarket Post Counter)",
            scheduled_ms=base["end_ms"],
            handle=x[1].lower(),
            lo=lo,
            hi=hi,
            count_start_ms=int(start.timestamp() * 1000),
        )
    if not e["slug"].startswith("bun-") or m.get("sportsMarketType") != "moneyline":
        return
    parts = str(e.get("title", "")).split(" vs. ")
    if len(parts) != 2 or norm(parts[0]) == norm(parts[1]):
        return
    home, away = parts
    if (
        f"Bundesliga game between {home} and {away}" not in rules
        or "official match information from Bundesliga (https://www.bundesliga.com/en/bundesliga)"
        not in rules
    ):
        return
    stamp = utc_ms(m.get("gameStartTime") or e.get("startTime"))
    if stamp is None:
        return
    label = m.get("groupItemTitle")
    if (
        label in parts
        and f'If {label} wins, this market will resolve to "Yes".' in rules
    ):
        side = parts.index(label)
    elif label == "Draw" and "end in a draw?" in q and "draw" in rules.lower():
        side = 2
    else:
        return
    return dict(
        base,
        kind="openliga",
        family="bun",
        independent=True,
        source="OpenLigaDB (community, ODbL 1.0, www.openligadb.de)",
        scheduled_ms=stamp,
        home=home,
        away=away,
        team_side=side,
    )


def x_period(rows, market):
    periods = []
    for p in rows:
        end = utc_ms(p.get("endDate"))
        if (
            event_key(p.get("marketLink")) == market["event"]
            and utc_ms(p.get("startDate")) == market["count_start_ms"]
            and end in (market["end_ms"], market["end_ms"] - 1000)
            and re.fullmatch(r"[0-9a-f-]{36}", str(p.get("id", "")))
        ):
            periods.append(p["id"])
    return periods[0] if len(periods) == 1 else None


def x_facts(response, rows, received, previous, issued, *, baseline_only=False):
    if not rows:
        return []
    event = rows[0]["event"]
    if response.get("success") is not True:
        previous.pop(event, None)
        return []
    data = response.get("data") or {}
    m0 = rows[0]
    user = data.get("user") or {}
    if (
        user.get("platform") != "X"
        or norm(user.get("handle")) != m0["handle"]
        or x_period([data], m0) != m0["period_id"]
        or received < m0["count_start_ms"]
    ):
        previous.pop(event, None)
        return []
    stats = data.get("stats") or {}
    count = stats.get("total")
    if type(count) is not int or count < 0:
        previous.pop(event, None)
        return []
    finished = (
        stats.get("isComplete") is True
        and data.get("isActive") is False
        and received >= m0["end_ms"]
    )
    old = previous.get(event)
    previous[event] = (count, received, finished)
    # A retroactive count correction invalidates monotonic readings in this window.
    if old and count < old[0]:
        issued.add((event, "corrected"))
    if baseline_only or not old or old[2] or (event, "corrected") in issued:
        return []
    out = []
    for m in rows:
        cid = m["condition_id"]
        if cid in issued:
            continue
        lo, hi = m["lo"], m["hi"]
        if finished:
            side = "Yes" if count >= lo and (hi is None or count <= hi) else "No"
        elif received <= m["end_ms"] and hi is not None and old[0] <= hi < count:
            side = "No"
        elif received <= m["end_ms"] and hi is None and old[0] < lo <= count:
            side = "Yes"
        else:
            continue
        issued.add(cid)
        # updatedAt belongs to the tracking configuration, not publication of this count.
        f = fact(m, side, None, received, f"{event}/count-{count}", False, old[1])
        f.update(source_count=count, terminal_counter=finished)
        out.append(f)
    return out


def fixture(matches, m):
    out = [
        g
        for g in matches
        if g.get("leagueShortcut") == "bl1"
        and utc_ms(g.get("matchDateTimeUTC")) == m["scheduled_ms"]
        and norm((g.get("team1") or {}).get("teamName")) == norm(m["home"])
        and norm((g.get("team2") or {}).get("teamName")) == norm(m["away"])
    ]
    return out[0] if len(out) == 1 else None


def score_state(match, received):
    terminal = match.get("matchIsFinished") is True
    if terminal:
        final = [
            r
            for r in match.get("matchResults") or []
            if r.get("resultTypeKind") == "After90Minutes"
        ]
        if len(final) != 1:
            return
        score = (final[0].get("pointsTeam1"), final[0].get("pointsTeam2"))
    else:
        goals = match.get("goals")
        if not isinstance(goals, list):
            return
        score = (0, 0)
        for g in goals:
            if g.get("isOvertime") is True:
                return
            nxt = g.get("scoreTeam1"), g.get("scoreTeam2")
            if any(type(n) is not int for n in nxt) or (
                nxt[0] - score[0],
                nxt[1] - score[1],
            ) not in {(1, 0), (0, 1)}:
                return
            score = nxt
    if any(type(n) is not int or n < 0 for n in score):
        return
    return score, terminal, received


def liga_facts(games, markets, received, previous, issued):
    out = []
    for m in markets:
        game = fixture(games, m)
        if not game or received < m["scheduled_ms"]:
            continue
        current = score_state(game, received)
        cid = m["condition_id"]
        old = previous.get(cid)
        if not current:
            previous.pop(cid, None)
            continue
        previous[cid] = current
        if not old or old[1] or current[:2] == old[:2]:
            continue
        (home, away), terminal, _ = current
        if terminal:
            winner = 0 if home > away else 1 if away > home else 2
        else:
            change = (home - old[0][0], away - old[0][1])
            if change not in {(1, 0), (0, 1)}:
                continue
            winner = int(change[1] == 1)
            # Intermediate goal has one natural direction only, the scoring team's Yes market.
            if m["team_side"] != winner:
                continue
        dedup = cid, home, away, terminal
        if dedup in issued:
            continue
        issued.add(dedup)
        side = "Yes" if winner == m["team_side"] else "No"
        # Update time covers the entire record; a goal's match minute isn't a UTC publication timestamp.
        f = fact(
            m,
            side,
            None,
            received,
            f"{game['matchID']}/{home}-{away}/{terminal}",
            False,
            old[2],
        )
        f.update(source_score=[home, away], terminal_score=terminal)
        out.append(f)
    return out


class Channel:
    def __init__(self, name, emit, end, interval, ua):
        self.name, self.emit, self.end, self.interval, self.ua = (
            name,
            emit,
            end,
            interval,
            ua,
        )
        DATA.mkdir(parents=True, exist_ok=True)
        self.gate = DATA / (name + ".last-request")
        self.halt = DATA / (name + ".refused")

    def status(self, state, **info):
        self.emit(dict(t=state, feed=self.name, ms=now_ms(), **info))

    def get(self, url, *, on_timeout=None, retry=False):
        if self.halt.exists():
            raise StopIteration
        last = float(self.gate.read_text()) if self.gate.exists() else 0
        now = time.time()
        target = max(
            now + (self.interval if retry else 0),
            last + self.interval + random.uniform(0, 0.4),
        )
        # A retry needs room for the full socket timeout before the segment/protected boundary.
        reserve = REQUEST_TIMEOUT_S if retry else 0
        if target + reserve >= self.end:
            raise StopIteration
        time.sleep(max(0, target - time.time()))
        if time.time() + reserve >= self.end or self.halt.exists():
            raise StopIteration
        self.gate.write_text(str(time.time()))
        try:
            req = Request(
                url, headers={"User-Agent": self.ua, "Accept": "application/json"}
            )
            with urlopen(req, timeout=REQUEST_TIMEOUT_S) as response:
                if urlparse(response.geturl()).netloc != urlparse(url).netloc:
                    raise ValueError("unexpected host")
                body = response.read(4_000_001)
                received = now_ms()
                if retry and time.time() >= self.end:
                    raise StopIteration
                if len(body) > 4_000_000:
                    raise ValueError("oversized reply")
                if self.name == "openliga":
                    (DATA / "openliga.transient-count").unlink(missing_ok=True)
                if "/getlastchangedate/" in url:
                    stamp = body.decode("ascii").strip().strip('"')
                    if not re.fullmatch(r"[0-9T:.+Z-]{10,40}", stamp):
                        raise ValueError("invalid change-date marker")
                    return stamp, received
                return json.loads(body), received
        except HTTPError as e:
            if e.code in (403, 429, 451):
                self.halt.write_text(str(e.code))
                self.status("refused", code=e.code)
                raise StopIteration from e
            raise
        except (TimeoutError, URLError) as exc:
            # A bare URLError can also represent DNS, TLS or another ambiguous failure.
            if (
                on_timeout
                and (
                    isinstance(exc, TimeoutError)
                    or isinstance(exc.reason, TimeoutError)
                )
                and on_timeout(exc)
            ):
                return self.get(url, retry=True)
            raise


def x_loop(markets, channel):
    retry_used = False
    baseline_needed = set()

    def on_timeout(exc):
        nonlocal retry_used
        if retry_used:
            return False
        retry_used = True
        baseline_needed.update(m["event"] for m in markets)
        channel.status(
            "gap",
            reason=type(exc).__name__,
            network_timeout=True,
            recovery="single_retry_if_time",
        )
        return True

    ids = defaultdict(list)
    by_handle = defaultdict(list)
    for m in markets:
        by_handle[m["handle"]].append(m)
    for handle, rows in by_handle.items():
        active = "true" if all(now_ms() < m["end_ms"] for m in rows) else "false"
        listing, _ = channel.get(
            f"{X}/users/{quote(handle)}/trackings?platform=X&activeOnly={active}",
            on_timeout=on_timeout,
        )
        for m in rows:
            uid = (
                x_period(listing.get("data", []), m)
                if listing.get("success") is True
                else None
            )
            if uid:
                ids[uid].append(dict(m, period_id=uid))
            else:
                channel.status(
                    "censored",
                    reason="unmatched_tracking_period",
                    condition_id=m["condition_id"],
                )
    prev, issued = {}, set()
    while ids:
        for uid, rows in ids.items():
            response, received = channel.get(
                f"{X}/trackings/{uid}?includeStats=true", on_timeout=on_timeout
            )
            event = rows[0]["event"]
            baseline = event in baseline_needed
            facts = x_facts(
                response, rows, received, prev, issued, baseline_only=baseline
            )
            if event in prev:
                baseline_needed.discard(event)
                value, _, terminal = prev[event]
                channel.emit(
                    dict(
                        t="source_poll",
                        feed="xtracker",
                        ms=received,
                        event=event,
                        total=value,
                        counter_complete=terminal,
                        contracts=len(rows),
                        corrected=(event, "corrected") in issued,
                        **({"baseline_after_gap": True} if baseline else {}),
                    )
                )
            else:
                channel.status(
                    "censored",
                    event=event,
                    reason="tracking_identity_or_stats_unavailable",
                )
            for f in facts:
                channel.emit(dict(t="fact", feed="xtracker", ms=received, f=f))


def liga_loop(markets, channel):
    scheduled = [
        m
        for m in markets
        if m["scheduled_ms"] - 120_000 <= now_ms() <= m["scheduled_ms"] + 3 * 3600_000
    ]
    if not scheduled:
        return
    seasons = {
        datetime.fromtimestamp(m["scheduled_ms"] / 1000, ZoneInfo("Europe/Berlin"))
        for m in scheduled
    }
    groups = defaultdict(list)
    for season in sorted({t.year if t.month >= 7 else t.year - 1 for t in seasons}):
        cache = DATA / f"openliga-bl1-{season}.json"
        if cache.exists() and time.time() - cache.stat().st_mtime < 8 * 3600:
            fixtures = json.loads(cache.read_text())
        else:
            fixtures, _ = channel.get(f"{OL}/getmatchdata/bl1/{season}")
            fixtures = [
                {
                    k: g.get(k)
                    for k in ("matchID", "group", "leagueShortcut", "matchDateTimeUTC")
                }
                | {s: {"teamName": g[s]["teamName"]} for s in ("team1", "team2")}
                for g in fixtures
            ]
            temp = cache.with_suffix(".tmp")
            temp.write_text(json.dumps(fixtures))
            temp.replace(cache)
        for m in scheduled:
            g = fixture(fixtures, m)
            n = (g.get("group") or {}).get("groupOrderID") if g else None
            if type(n) is int:
                groups[(season, n)].append(m)
    prev, issued, markers = {}, set(), {}
    while groups:
        for (season, n), rows in groups.items():
            path = f"bl1/{season}/{n}"
            changed, _ = channel.get(f"{OL}/getlastchangedate/{path}")
            if not isinstance(changed, str) or markers.get(path) == changed:
                continue
            games, received = channel.get(f"{OL}/getmatchdata/{path}")
            for f in liga_facts(games, rows, received, prev, issued):
                channel.emit(dict(t="fact", feed="openliga", ms=received, f=f))
            channel.emit(
                dict(
                    t="source_poll",
                    feed="openliga",
                    ms=received,
                    group=path,
                    contracts=len(rows),
                )
            )
            markers[path] = changed


def record(markets, emit, end_epoch_s):
    """One loop per independently rate-limited host, censored on unverified bindings or refusals."""

    def loop(kind, rows):
        contact = os.getenv(CONTACT_ENV, "")
        # OpenLiga terms ask for a reachable contact. No personal or project identifier
        # is added automatically. Only an explicitly configured operator contact is sent.
        approved = re.fullmatch(
            r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9._/-]*)?", contact
        )
        ua = UA if kind == "xtracker" or not approved else f"{UA} (+{contact})"
        channel = Channel(kind, emit, end_epoch_s, 32 if kind == "openliga" else 3, ua)
        if channel.halt.exists():
            channel.status("censored", reason="prior_refusal")
            return
        if kind == "openliga" and not approved:
            channel.status(
                "censored", reason="no_authorized_public_contact_for_provider_terms"
            )
            return
        try:
            (x_loop if kind == "xtracker" else liga_loop)(rows, channel)
        except StopIteration:
            pass
        except (
            HTTPError,
            URLError,
            TimeoutError,
            KeyError,
            TypeError,
            ValueError,
            OSError,
        ) as exc:
            channel.status("gap", reason=type(exc).__name__)
            if (
                kind == "openliga"
                and isinstance(exc, HTTPError)
                and 500 <= exc.code < 600
            ):
                failures = DATA / "openliga.transient-count"
                count = min(
                    6, int(failures.read_text()) + 1 if failures.exists() else 1
                )
                failures.write_text(str(count))
                channel.gate.write_text(str(time.time() + min(3600, 60 * 2**count)))

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(loop, k, rows)
            for k in ("xtracker", "openliga")
            if (rows := [m for m in markets if m["kind"] == k])
        ]
        for job in jobs:
            job.result()
