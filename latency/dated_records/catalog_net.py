"""Paced reads from Polymarket Gamma. Store public request hashes and selected response fields."""

from contextlib import closing
import fcntl
from hashlib import sha256
from http.client import HTTPSConnection
import json
import shutil
import subprocess
from pathlib import Path
import time
from urllib.parse import urlencode

from latency.disk_policy import DATED_RECORDS_LIMIT, RECORDER_STOP
from latency.forward_paper.legacy import bytes_used
from latency.run import DATA, load_json, write_json
from latency.tape_sweep.fetch import exclusion_until, retry_after
from .settlement_history import record as record_settlement

ROOT = DATA / "dated-records"
HOST = "gamma-api.polymarket.com"
MAX = 32_000_000
MARKET_FIELDS = (
    "id",
    "conditionId",
    "clobTokenIds",
    "outcomes",
    "outcomePrices",
    "closed",
    "active",
    "archived",
    "acceptingOrders",
    "enableOrderBook",
    "slug",
    "question",
    "groupItemTitle",
    "endDate",
    "closedTime",
    "description",
    "resolutionSource",
    "umaResolutionStatus",
    "acceptingOrdersTimestamp",
    "updatedAt",
    "orderPriceMinTickSize",
    "orderMinSize",
)
EVENT_FIELDS = (
    "id",
    "slug",
    "title",
    "description",
    "resolutionSource",
    "active",
    "closed",
    "endDate",
    "closedTime",
    "startDate",
    "updatedAt",
    "archived",
)


class Deferred(Exception):
    """Host or experiment protection prevents an observation."""


def selected(obj, fields):
    return {k: obj[k] for k in fields if k in obj}


def normalized_event(e):
    tags = [t["slug"] for t in e.get("tags") or [] if t.get("slug")]
    return {
        **selected(e, EVENT_FIELDS),
        "tags": tags,
        "markets": [selected(m, MARKET_FIELDS) for m in e.get("markets") or []],
    }


class Gamma:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.net = self.root / "gamma-pages"
        self.net.mkdir(exist_ok=True)
        self.proof = []
        self.next_disk_check = 0

    def page(self, path, params, *, ttl=0):
        query = path + ("?" + urlencode(params) if params else "")
        k = sha256(query.encode()).hexdigest()
        dest = self.net / (k + ".json")
        if ttl and dest.exists():
            old = load_json(dest)
            if (
                old["request"] == query
                and old["received_ms"] > (time.time() - ttl) * 1000
            ):
                self.proof.append(
                    selected(
                        old, ("request", "received_ms", "response_sha256", "bytes")
                    )
                )
                return old
        policy = self.root / "gamma-policy.json"
        with (self.root / "gamma.lock").open("a") as hold:
            fcntl.flock(hold, fcntl.LOCK_EX)
            state = load_json(policy, {})
            if state.get("refused"):
                raise Deferred("gamma_host_http_403")
            if state.get("until", 0) > time.time():
                raise Deferred("gamma_host_http_429")
            time.sleep(
                max(0, state.get("last", 0) + state.get("gap", 2.1) - time.time())
            )
            if time.monotonic() >= self.next_disk_check:
                total_space = bytes_used()
                own_bytes = (
                    int(
                        subprocess.check_output(
                            ["du", "-sk", str(self.root)], text=True
                        ).split()[0]
                    )
                    * 1024
                )
                if (
                    total_space + MAX >= RECORDER_STOP
                    or shutil.disk_usage(self.root).free < 2_000_000_000
                ):
                    raise Deferred("disk_guard")
                if own_bytes + MAX >= DATED_RECORDS_LIMIT:
                    raise Deferred("catalog_storage_guard")
                self.next_disk_check = time.monotonic() + 60
            if exclusion_until(time.time(), safety=35):
                raise Deferred("protected_macro_window")
            state["last"] = time.time()
            write_json(policy, state)
            with closing(HTTPSConnection(HOST, timeout=12)) as conn:
                conn.request(
                    "GET",
                    query,
                    headers={
                        "User-Agent": "research-probe/1.0",
                        "Accept": "application/json",
                    },
                )
                with closing(conn.getresponse()) as response:
                    code = response.status
                    if code == 403:
                        state["refused"] = True
                        write_json(policy, state)
                        raise Deferred("gamma_host_http_403")
                    if code == 429:
                        state["until"] = time.time() + max(
                            90, retry_after(response.headers, time.time())
                        )
                        state["gap"] = max(4.2, state.get("gap", 2.1) * 2)
                        write_json(policy, state)
                        raise Deferred("gamma_host_http_429")
                    if code != 200:
                        raise Deferred(f"gamma_http_{code}")
                    raw = response.read(MAX + 1)
        if len(raw) > MAX:
            raise Deferred("response_over_limit")
        obj = json.loads(raw)
        if path in ("/public-search", "/events/keyset"):
            if not isinstance(obj, dict) or not isinstance(obj.get("events"), list):
                raise Deferred("malformed_event_page")
            items = obj["events"]
        else:
            items = [obj]
        page = dict(
            request=query,
            received_ms=time.time_ns() // 1_000_000,
            response_sha256=sha256(raw).hexdigest(),
            bytes=len(raw),
            events=[normalized_event(x) for x in items],
            pagination=obj.get("pagination"),
            next_cursor=obj.get("next_cursor"),
        )
        record_settlement(self.root, page)
        write_json(dest, page)
        self.proof.append(
            selected(page, ("request", "received_ms", "response_sha256", "bytes"))
        )
        return page
