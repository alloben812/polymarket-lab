"""Full, read-only Gamma catalogue of postgame match-winner markets (R3-02, 5.11)."""

from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
import fcntl
import hashlib
import json
import shutil
import time

from pmlab.gamma import jfield
from latency.dated_records.catalog_net import ROOT as GAMMA_HOME
from latency.disk_policy import RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.rewards.capture import ASSET, ID, Client, Failure
from latency.rewards.families import raw_family
from latency.run import DATA, load_json, write_json
from latency.tape_sweep.fetch import exclusion_until

ROOT = DATA / "postgame"
MIN = 60_000
DAY = 1440 * MIN
LENGTH = {
    "soccer": 105,
    "nba": 130,
    "nfl": 180,
    "ncaa-football": 180,
    "tennis": 60,
    "dota2": 60,
    "cs2": 60,
}
SPORT = {
    "soccer-top-ml": "soccer",
    "soccer-other-ml": "soccer",
    "soccer-intl-ml": "soccer",
    "nba-ml": "nba",
    "nfl-ml": "nfl",
    "cfb-ml": "ncaa-football",
    "tennis-ml": "tennis",
    "esports-dota2-ml": "dota2",
    "esports-cs2-ml": "cs2",
}
PAGE = 250


def now_ms():
    return time.time_ns() // 1_000_000


def stamp(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000) if dt.utcoffset() is not None else None
    except ValueError:
        return None


def array(value):
    try:
        v = jfield(value)
    except (ValueError, TypeError):
        return []
    return v if isinstance(v, list) else []


def number(value):
    try:
        n = Decimal(str(value))
        return str(n) if n.is_finite() and n > 0 else None
    except InvalidOperation:
        return None


def market(raw, received, wall, previous=None, *, watched=False):
    if raw.get("sportsMarketType") != "moneyline":
        return None, "not_full_game_moneyline"
    tags = [
        x["slug"]
        for x in raw.get("tags") or []
        if isinstance(x, dict) and x.get("slug")
    ]
    slug = raw.get("slug") or ""
    family = (
        "nfl-ml"
        if slug.startswith("nfl-")
        else raw_family(dict(slug=slug, tags=tags, sportsMarketType="moneyline"))
    )
    if family not in SPORT:
        return None, "outside_protocol_family"
    sport = SPORT[family]
    cid = str(raw.get("conditionId") or "").lower()
    tokens = array(raw.get("clobTokenIds"))
    labels = array(raw.get("outcomes"))
    if (
        not ID.fullmatch(cid)
        or len(tokens) != 2
        or not all(isinstance(t, str) and ASSET.fullmatch(t) for t in tokens)
        or tokens[0] == tokens[1]
        or len(labels) != 2
        or not all(isinstance(v, str) and v for v in labels)
        or labels[0] == labels[1]
    ):
        return None, "invalid_binary_identity"
    start = stamp(raw.get("gameStartTime"))
    if start is None:
        return None, "missing_exact_game_start"
    if not watched and previous is None and not wall - DAY <= start <= wall + DAY:
        return None, "outside_discovery_window"
    events = raw.get("events") or []
    if not (len(events) == 1 and events[0].get("id") and events[0].get("slug")):
        return None, "ambiguous_event"
    if previous and list(zip(previous["tokens"], previous["outcomes"])) != list(
        zip(tokens, labels)
    ):
        return None, "changed_token_order"
    scheduled = start + LENGTH[sport] * MIN
    closed, active = raw.get("closed") is True, raw.get("active") is True
    accepting = raw.get("acceptingOrders")
    enabled = raw.get("enableOrderBook")
    archived = raw.get("archived") is True
    prices = array(raw.get("outcomePrices"))
    try:
        marks = [Decimal(str(x)) for x in prices]
    except InvalidOperation:
        marks = []
    winner = tokens[marks.index(1)] if closed and marks in ([0, 1], [1, 0]) else None
    eligible = (
        active and not closed and not archived and accepting is True and enabled is True
    )
    return dict(
        condition_id=cid,
        tokens=tokens,
        outcomes=labels,
        slug=slug,
        family=family,
        sport=sport,
        event_id=str(events[0]["id"]),
        event_slug=events[0]["slug"],
        start_ms=start,
        game_start_time=raw["gameStartTime"],
        start_source="Gamma.gameStartTime",
        min_game_minutes=LENGTH[sport],
        earliest_event_ms=scheduled,
        watch_from_ms=scheduled - 15 * MIN,
        end_ms=stamp(raw.get("endDate")),
        closed_ms=stamp(raw.get("closedTime")),
        active=active,
        closed=closed,
        archived=archived,
        accepting_orders=accepting,
        enable_order_book=enabled,
        eligible=eligible,
        recordable=eligible and wall >= scheduled - 15 * MIN,
        resolved=winner is not None,
        winner_token=winner,
        winning_asset_id=winner,
        tick_size=number(raw.get("orderPriceMinTickSize")),
        min_order_size=number(raw.get("orderMinSize")),
        observed_ms=received,
        first_discovered_ms=(previous or {}).get("first_discovered_ms", received),
        metadata_stale=False,
        late_discovery=(previous or {}).get(
            "late_discovery", received > scheduled - 5 * MIN
        ),
    ), None


def active_policy(root, policy):
    rewards = load_json(DATA / "rewards/refused.json", {})
    if policy.get("refused") or rewards.get("stage") == "gamma":
        raise RuntimeError("gamma_refused")
    if (
        max(
            policy.get("until", 0),
            load_json(DATA / "rewards/rate.json", {}).get("until", 0),
        )
        > time.time()
    ):
        raise RuntimeError("gamma_backoff")
    if exclusion_until(time.time(), safety=60):
        raise RuntimeError("protected_macro_window")
    if (root / "STOP").exists():
        raise RuntimeError("postgame_stop")


class PublicGamma:
    def __init__(self, root, policy_home=GAMMA_HOME):
        self.root = root
        self.policy_home = policy_home
        self.policy_home.mkdir(parents=True, exist_ok=True)
        self.client = Client()
        self.next_disk = 0.0

    def page(self, params):
        path = self.policy_home / "gamma-policy.json"
        with (self.policy_home / "gamma.lock").open("a") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            policy = load_json(path, {})
            active_policy(self.root, policy)
            gap = max(2.1, policy.get("gap", 2.1))
            time.sleep(max(0, policy.get("last", 0) + gap - time.time()))
            if time.monotonic() >= self.next_disk:
                if (
                    allocated_bytes(DATA) >= RECORDER_STOP
                    or shutil.disk_usage(self.root).free < 2_000_000_000
                ):
                    raise RuntimeError("disk_guard")
                self.next_disk = time.monotonic() + 60
            active_policy(self.root, policy)
            policy["last"] = time.time()
            write_json(path, policy)
            try:
                # /markets/keyset uses the bounded /markets client with a fixed route suffix.
                obj, _, received = self.client.request(
                    "gamma", time.time() + 25, query=params, market_id="/keyset"
                )
                return obj, received
            except Failure as exc:
                if exc.reason in ("http_401", "http_403", "http_451"):
                    policy["refused"] = exc.reason
                elif exc.reason == "http_429":
                    policy.update(until=time.time() + max(90, exc.retry), gap=gap * 2)
                write_json(path, policy)
                raise


def scan(root, fetch, wall):
    old = load_json(root / "catalog.json", {}).get("markets", [])
    prior = {m["condition_id"]: m for m in old}
    retain = set(load_json(root / "retain.json", {}).get("condition_ids", []))
    found, excluded, inventory = {}, Counter(), Counter()
    pages = []

    def walk(params, requested=None):
        cursor = None
        used = set()
        while True:
            query = dict(
                params, limit=PAGE, include_tag="true", order="id", ascending="true"
            )
            if cursor:
                query["after_cursor"] = cursor
            obj, received = fetch(query)
            rows = obj["markets"]
            if not isinstance(rows, list):
                raise ValueError("malformed Gamma markets")
            ids = []
            for raw in rows:
                cid = str(raw.get("conditionId") or "").lower()
                if requested is not None and cid not in requested:
                    raise ValueError("unexpected retained market")
                if requested is None and (
                    raw.get("sportsMarketType") != "moneyline"
                    or raw.get("closed") is not False
                ):
                    raise ValueError("Gamma moneyline or closed filter mismatch")
                ids.append(cid)
                if requested is None:
                    inventory["open_moneyline_rows"] += 1
                m, reason = market(
                    raw,
                    received,
                    wall,
                    prior.get(cid),
                    watched=cid in retain,
                )
                if m:
                    if cid in found and found[cid]["tokens"] != m["tokens"]:
                        raise ValueError("conflicting tokens")
                    found[cid] = m
                elif reason:
                    excluded[reason] += 1
            pages.append(
                dict(
                    scope="discovery" if requested is None else "retained",
                    received_ms=received,
                    rows=len(rows),
                    condition_ids_sha256=hashlib.sha256(
                        "\n".join(ids).encode()
                    ).hexdigest(),
                )
            )
            nxt = obj.get("next_cursor")
            if not nxt:
                break
            if not rows or nxt in used:
                raise ValueError("invalid keyset cursor")
            used.add(nxt)
            cursor = nxt

    walk(dict(sports_market_types="moneyline", closed="false"))
    pending = sorted(
        (retain | {cid for cid, m in prior.items() if not m["resolved"]}) - found.keys()
    )
    for i in range(0, len(pending), 50):
        ids = pending[i : i + 50]
        walk(dict(condition_ids=ids, closed="any"), set(ids))
    missing = sorted(set(pending) - found.keys())
    for cid, m in prior.items():
        if cid not in found:
            found[cid] = dict(
                m,
                metadata_stale=not m["resolved"],
                recordable=m["recordable"] and not m["closed"],
                eligible=False if not m["resolved"] else m["eligible"],
            )
    markets = sorted(found.values(), key=lambda m: (m["start_ms"], m["condition_id"]))
    return dict(
        schema_version=1,
        observed_ms=now_ms(),
        source="https://gamma-api.polymarket.com/markets/keyset",
        discovery_start_ms=wall - DAY,
        discovery_end_ms=wall + DAY,
        markets=markets,
        coverage=dict(
            complete_open_moneyline_walk=True,
            rows=inventory["open_moneyline_rows"],
            pages=pages,
            excluded=dict(excluded),
            missing_followup_ids=missing,
            by_sport={
                sport: sum(m["sport"] == sport for m in markets) for sport in LENGTH
            },
            recordable=sum(m["recordable"] for m in markets),
            markets=len(markets),
        ),
    )


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    status = ROOT / "catalog-status.json"
    with (ROOT / "catalog.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        start = now_ms()
        write_json(status, dict(state="scanning", started_ms=start))
        try:
            doc = scan(ROOT, PublicGamma(ROOT).page, start)
            write_json(ROOT / "catalog.json", doc)
        except Exception as exc:
            write_json(
                status,
                dict(
                    state="deferred",
                    started_ms=start,
                    updated_ms=now_ms(),
                    reason=str(exc)[:320],
                ),
            )
            raise
        c = doc["coverage"]
        note = dict(
            state="complete",
            started_ms=start,
            updated_ms=doc["observed_ms"],
            duration_ms=doc["observed_ms"] - start,
            markets=c["markets"],
            recordable=c["recordable"],
            pages=len(c["pages"]),
            open_moneyline_rows=c["rows"],
            by_sport=c["by_sport"],
            missing_followup=len(c["missing_followup_ids"]),
            excluded=c["excluded"],
        )
        write_json(status, note)
        print(json.dumps(note, ensure_ascii=False))


if __name__ == "__main__":
    main()
