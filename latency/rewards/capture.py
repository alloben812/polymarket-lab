"""Public reward configurations and full aggregate books. No trading client."""

import gzip
import io
import json
import os
import re
import time
from collections import Counter
from contextlib import contextmanager
from http.client import HTTPSConnection
from urllib.parse import urlencode

import zstandard

from latency.run import DATA
from latency.tape_sweep.fetch import exclusion_until, retry_after

DEFAULT_GAP = 0.10
ROOT = DATA / "rewards"
HOSTS = {
    "multi": "clob.polymarket.com",
    "trades": "data-api.polymarket.com",
    "current": "clob.polymarket.com",
    "gamma": "gamma-api.polymarket.com",
    "market": "clob.polymarket.com",
    "books": "clob.polymarket.com",
}
PATHS = {
    "multi": "/rewards/markets/multi",
    "trades": "/v2/trades",
    "current": "/rewards/markets/current",
    "gamma": "/markets",
    "market": "/rewards/markets/",
    "books": "/books",
}
ID = re.compile(r"0x[0-9a-f]{64}")
ASSET = re.compile(r"[0-9]{1,80}")


def ms():
    return time.time_ns() // 1_000_000


def select(obj, fields):
    return {k: obj[k] for k in fields.split() if k in obj}


class Failure(Exception):
    def __init__(self, stage, reason, retry=0):
        super().__init__(stage, reason)
        self.stage = stage
        self.reason = reason
        self.retry = retry


class Client:
    def __init__(self, on_refusal=None):
        self.on_refusal = on_refusal
        self.pool = {}
        self.next_start = 0
        self.gap = DEFAULT_GAP
        self.requests = 0

    def request(self, stage, deadline, query=None, body=None, market_id=None):
        time.sleep(max(0, self.next_start - time.monotonic()))
        if exclusion_until(time.time(), safety=10):
            raise Failure(stage, "protected_macro_window")
        if time.time() >= deadline:
            raise Failure(stage, "minute_deadline")
        host = HOSTS[stage]
        if stage == "market" and not ID.fullmatch(market_id or ""):
            raise ValueError("invalid market identifier")
        path = (
            PATHS[stage]
            + (market_id or "")
            + ("?" + urlencode(query, doseq=True) if query else "")
        )
        payload = (
            json.dumps(body, separators=(",", ":")).encode()
            if body is not None
            else None
        )
        if stage == "books" and body is None or stage != "books" and body is not None:
            raise ValueError("invalid public data request")
        conn = self.pool.get(host)
        if conn is None:
            self.pool[host] = conn = HTTPSConnection(host, timeout=6)
        start = ms()
        self.next_start = time.monotonic() + self.gap
        self.requests += 1
        try:
            conn.request(
                "POST" if payload is not None else "GET",
                path,
                payload,
                {
                    "User-Agent": "research-probe/1.0",
                    "Content-Type": "application/json",
                    "Accept-Encoding": "gzip",
                },
            )
            response = conn.getresponse()
            if response.status != 200:
                delay = (
                    retry_after(response.headers, time.time())
                    if response.status == 429
                    else 0
                )
                failure = Failure(stage, "http_" + str(response.status), delay)
                if self.on_refusal and response.status in (401, 403, 429):
                    self.on_refusal(failure)
                raise failure
            raw = response.read(24_000_001)
            end = ms()
            if len(raw) > 24_000_000:
                raise Failure(stage, "body_limit")
            if response.getheader("Content-Encoding", "").lower() == "gzip":
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                    data = compressed.read(96_000_001)
            else:
                data = raw
            if len(data) > 96_000_000:
                raise Failure(stage, "json_limit")
            return json.loads(data), start, end
        except Failure:
            self.pool.pop(host, None)
            conn.close()
            raise
        except Exception as exc:
            self.pool.pop(host, None)
            conn.close()
            raise Failure(stage, type(exc).__name__) from exc


def config(row):
    cid = row["condition_id"]
    if not ID.fullmatch(cid):
        raise ValueError("invalid condition")
    return {
        **select(
            row,
            "condition_id native_daily_rate total_daily_rate rewards_min_size rewards_max_spread",
        ),
        "rewards_config": [
            select(x, "id start_date end_date rate_per_day total_rewards asset_address")
            for x in row["rewards_config"]
        ],
    }


def gamma(row):
    # Public market metadata only, including the question needed by the frozen family rule.
    cid = row["conditionId"]
    tokens = row["clobTokenIds"]
    tokens = json.loads(tokens) if isinstance(tokens, str) else tokens
    names = row["outcomes"]
    names = json.loads(names) if isinstance(names, str) else names
    if (
        not ID.fullmatch(cid)
        or len(tokens) != 2
        or len(set(tokens)) != 2
        or not all(ASSET.fullmatch(t) for t in tokens)
        or len(names) != 2
    ):
        raise ValueError("invalid binary market")
    events = row.get("events") or []
    tags = set()
    for e in [row, *events]:
        tags.update(
            str(x["slug"])
            for x in (e.get("tags") or [])
            if isinstance(x, dict) and x.get("slug")
        )
    return {
        **select(
            row,
            "conditionId slug question volume24hr volume24hrClob rewardsMinSize rewardsMaxSpread active closed acceptingOrders enableOrderBook secondsDelay gameStartTime orderMinSize orderPriceMinTickSize sportsMarketType endDate category subcategory",
        ),
        "tokens": tokens,
        "outcomes": names,
        "tags": sorted(tags),
        "events": [
            select(e, "slug seriesSlug category subcategory gameStartTime startTime")
            for e in events
        ],
        "clobRewards": [
            select(
                x, "id startDate endDate rewardsDailyRate rewardsAmount assetAddress"
            )
            for x in (row.get("clobRewards") or [])
        ],
    }


def book(row):
    return {
        **select(
            row,
            "market asset_id timestamp hash min_order_size tick_size neg_risk last_trade_price",
        ),
        **{
            side: [[r["price"], r["size"]] for r in row[side]]
            for side in ("bids", "asks")
        },
    }


def market_fallback(row, cid):
    if row["condition_id"] != cid:
        raise ValueError("fallback identity mismatch")
    tokens = row["tokens"]
    return gamma(
        {
            "conditionId": cid,
            "question": row.get("question"),
            "volume24hr": row.get("volume_24hr"),
            "slug": row.get("market_slug"),
            "events": [{"slug": row.get("event_slug")}],
            "clobTokenIds": [x["token_id"] for x in tokens],
            "outcomes": [x["outcome"] for x in tokens],
        }
    )


@contextmanager
def records(path):
    with path.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as reader:
        with io.TextIOWrapper(reader, encoding="utf-8") as text:
            yield (json.loads(line) for line in text)


def eligible(rows):
    return {cid for cid, row in rows.items() if float(row["total_daily_rate"]) > 0}


def capture(client, tick, root=ROOT):
    deadline = (tick + 1) * 60
    path = root / "minutes" / f"{tick}.jsonl.zst"
    temp = path.with_suffix(".zst.open")
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        raise ValueError("minute already sealed")
    if temp.exists():
        os.replace(
            temp, temp.with_name(f"{tick}.interrupted.{time.time_ns()}.zst.partial")
        )
    seen, metadata, collected = {}, {}, set()
    multi = {}
    multi_times = {}
    multi_closed = False
    repeated_multi = 0
    gamma_ids = set()
    missing_from_gamma = set()
    counts = Counter()
    errors = []
    start = ms()
    requests_before = client.requests
    closed = False
    duplicates = 0
    last_response_ms = 0
    with (
        temp.open("xb") as f,
        zstandard.ZstdCompressor(level=3, write_checksum=True).stream_writer(
            f, closefd=False
        ) as sink,
    ):

        def put(kind, **fields):
            data = json.dumps(
                {"type": kind, **fields}, separators=(",", ":"), allow_nan=False
            )
            sink.write(data.encode() + b"\n")

        def get(stage, **kwargs):
            nonlocal last_response_ms
            payload, sent, received = client.request(stage, deadline, **kwargs)
            if received > deadline * 1000:
                raise Failure(stage, "late_response")
            last_response_ms = max(last_response_ms, received)
            return payload, sent, received

        def issue(exc):
            errors.append(
                dict(stage=exc.stage, reason=exc.reason, retry_after_s=exc.retry)
            )

        def recoverable(exc):
            return exc.reason not in {
                "http_401",
                "http_403",
                "http_429",
                "minute_deadline",
                "late_response",
                "protected_macro_window",
            }

        put("start", minute=tick, start_ms=start)
        try:
            cursor = None
            cursors = set()
            while True:
                query = {"next_cursor": cursor} if cursor else {}
                doc, a, b = get("current", query=query)
                configs = [config(row) for row in doc["data"]]
                put("current", sent_ms=a, received_ms=b, configs=configs)
                for row in configs:
                    cid = row["condition_id"]
                    duplicates += int(cid in seen)
                    seen[cid] = row
                cursor = doc["next_cursor"]
                if cursor == "LTE=":
                    closed = True
                    break
                if not cursor or cursor in cursors:
                    raise Failure("current", "bad_cursor")
                cursors.add(cursor)
            # The separate CLOB listing includes inactive markets. With the documented
            # descending rate ordering, stop after the first all-zero page.
            cursor = None
            cursors = set()
            try:
                while True:
                    query = dict(
                        order_by="rate_per_day", position="DESC", page_size=500
                    )
                    if cursor:
                        query["next_cursor"] = cursor
                    doc, a, b = get("multi", query=query)
                    clean = []
                    for raw in doc["data"]:
                        row = select(
                            raw,
                            "condition_id question market_slug event_id event_slug rewards_min_size rewards_max_spread volume_24hr end_date",
                        )
                        cid = row["condition_id"]
                        if not ID.fullmatch(cid):
                            raise ValueError("invalid rewards market ID")
                        row["rewards_config"] = [
                            select(
                                x,
                                "id asset_address rate_per_day total_rewards start_date end_date",
                            )
                            for x in raw["rewards_config"]
                        ]
                        row["tokens"] = [
                            select(x, "token_id outcome") for x in raw["tokens"]
                        ]
                        if any(
                            float(x["rate_per_day"]) > 0 for x in row["rewards_config"]
                        ):
                            repeated_multi += int(cid in multi)
                            multi[cid] = row
                            multi_times[cid] = (a, b)
                            clean.append(row)
                    put(
                        "multi",
                        sent_ms=a,
                        received_ms=b,
                        markets=clean,
                        page_rows=len(doc["data"]),
                    )
                    cursor = doc.get("next_cursor")
                    if not clean or cursor in (None, "LTE="):
                        multi_closed = True
                        break
                    if cursor in cursors:
                        raise Failure("multi", "bad_cursor")
                    cursors.add(cursor)
            except Failure as exc:
                if not recoverable(exc):
                    raise
                issue(exc)
            wanted = sorted(eligible(seen) | set(multi))
            # Distribute the last batch across the universe in deadline-truncated minutes.
            if wanted:
                offset = (tick * 347) % len(wanted)
                wanted = wanted[offset:] + wanted[:offset]
            for i in range(0, len(wanted), 80):
                batch = wanted[i : i + 80]
                try:
                    rows, a, b = get(
                        "gamma",
                        query={
                            "condition_ids": batch,
                            "limit": len(batch),
                            "include_tag": "true",
                        },
                    )
                    cleaned = [gamma(row) for row in rows]
                    ids = {row["conditionId"] for row in cleaned}
                    if len(ids) != len(cleaned) or not ids.issubset(batch):
                        raise Failure("gamma", "identity_mismatch")
                    put("gamma", sent_ms=a, received_ms=b, markets=cleaned)
                    metadata.update((row["conditionId"], row) for row in cleaned)
                    gamma_ids.update(ids)
                    missing_from_gamma.update(set(batch) - ids)
                except Failure as exc:
                    if not recoverable(exc):
                        raise
                    issue(exc)
            # Explicitly request closed markets for recent/stale entries that disappeared
            # from Gamma's default listing. Keep CLOB-native tokens when Gamma omits them.
            missing = sorted(missing_from_gamma)
            for i in range(0, len(missing), 80):
                batch = missing[i : i + 80]
                try:
                    rows, a, b = get(
                        "gamma",
                        query={
                            "condition_ids": batch,
                            "limit": len(batch),
                            "include_tag": "true",
                            "closed": "true",
                        },
                    )
                    cleaned = [gamma(row) for row in rows]
                    ids = {row["conditionId"] for row in cleaned}
                    if len(ids) != len(cleaned) or not ids.issubset(batch):
                        raise Failure("gamma", "identity_mismatch")
                    put("gamma", sent_ms=a, received_ms=b, markets=cleaned)
                    metadata.update((row["conditionId"], row) for row in cleaned)
                    gamma_ids.update(ids)
                except Failure as exc:
                    if not recoverable(exc):
                        raise
                    issue(exc)
            missing_from_gamma = (missing_from_gamma | set(multi)) - gamma_ids
            for cid in sorted(missing_from_gamma):
                try:
                    if cid in multi:
                        raw = multi[cid]
                        a, b = multi_times[cid]
                    else:
                        doc, a, b = get("market", market_id=cid)
                        if len(doc["data"]) != 1:
                            raise Failure("market", "missing_market")
                        raw = doc["data"][0]
                    row = market_fallback(raw, cid)
                    put("fallback", sent_ms=a, received_ms=b, markets=[row])
                    metadata[cid] = row
                except Failure as exc:
                    if not recoverable(exc):
                        raise
                    issue(exc)
            by_token = {t: cid for cid, row in metadata.items() for t in row["tokens"]}
            if len(by_token) != 2 * len(metadata):
                raise Failure("meta", "duplicate_token")
            order = list(by_token)
            for i in range(0, len(order), 480):
                batch = order[i : i + 480]
                try:
                    rows, a, b = get("books", body=[{"token_id": t} for t in batch])
                    batch_set = set(batch)
                    clean = []
                    for raw in rows:
                        token = raw["asset_id"]
                        if (
                            token not in batch_set
                            or raw.get("market") != by_token[token]
                        ):
                            raise Failure("books", "identity_mismatch")
                        batch_set.remove(token)
                        clean.append(book(raw))
                    put("books", sent_ms=a, received_ms=b, books=clean)
                    for row in clean:
                        collected.add(row["asset_id"])
                        counts[row["market"]] += 1
                except Failure as exc:
                    if not recoverable(exc):
                        raise
                    issue(exc)
        except Failure as exc:
            issue(exc)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            issue(Failure("schema", type(exc).__name__))
        current_active = eligible(seen)
        active = current_active | set(multi)
        full = sum(n == 2 for n in counts.values())
        books_complete = closed and multi_closed and full == len(active)
        info = dict(
            minute=tick,
            requested_ms=start,
            finished_ms=ms(),
            last_response_ms=last_response_ms,
            raw_market_configs=len(seen),
            universe_closed=closed,
            repeated_ids=duplicates,
            eligible=len(active),
            current_eligible=len(current_active),
            multi_eligible=len(multi),
            multi_closed=multi_closed,
            multi_repeated_ids=repeated_multi,
            multi_only=len(set(multi) - current_active),
            current_only=len(current_active - set(multi)),
            gamma_markets=len(gamma_ids),
            fallback_markets=len(metadata) - len(gamma_ids),
            metadata_missing=len(active) - len(metadata),
            book_tokens=len(collected),
            both_books=full,
            books_complete=books_complete,
            complete=books_complete
            and len(gamma_ids) == len(active)
            and not errors
            and not duplicates
            and not repeated_multi,
            errors=errors,
            requests=client.requests - requests_before,
        )
        put("end", **info)
    os.replace(temp, path)
    return dict(**info, bytes=path.stat().st_size)
