"""Observe final public token payouts for existing C-13 exposure. No credentials or orders."""

from collections import defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
import fcntl
from http.client import HTTPException, HTTPSConnection
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode

from latency.disk_policy import RECORDER_STOP
from latency.run import write_json
from latency.tape_sweep import fetch
from . import capture, service
from .quoter_store import get, put
from .quoter_variants import STRATEGIES, account_home

MINUTE = 60_000
INTERVAL = 900
LABEL = "lab.polymarket.rewards-quoter-settlement"
SOURCE = "https://data-api.polymarket.com/v2/tokens"
KEY = "settlement_interest"


def needed(state, *, track_fills=False):
    cids = set(state.get("filled_print_ids", {})) if track_fills else set()
    for account in state["accounts"].values():
        cids.update(
            cid
            for cid, m in account["markets"].items()
            if any(x > 1e-9 for x in m["qty"]) or m["uncertain"]
        )
        cids.update(row["cid"] for row in account["pending"])
    return cids.difference(state["settlements"])


def record_interest(db, tick, current, quoted, state, tokens, *, track_fills=False):
    """Inside the ledger transaction; derive evidence from a sealed snapshot, never its future."""
    old = get(db, KEY, {})
    rows = {r["cid"]: r for r in quoted}
    next_rows = {}
    for cid in sorted(needed(state, track_fills=track_fills)):
        if not capture.ID.fullmatch(cid):
            continue
        pair = tokens.get(cid)
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or len(set(pair)) != 2
            or not all(isinstance(t, str) and capture.ASSET.fullmatch(t) for t in pair)
        ):
            continue
        prev = old.get(cid, {})
        if prev and prev["tokens"] != pair:
            raise ValueError("held token identities changed")
        info = dict(prev, tokens=pair)
        observed = current["markets"].get(cid)
        for row in (rows.get(cid) or {}, observed or {}):
            if row.get("end_ms") is not None:
                info["end_ms"] = row["end_ms"]
        # Missing even from a complete reward list can mean mere removal of funding.
        # Only request such a market once its last known market end has passed.
        if observed:
            info.pop("missing_since", None)
            if observed.get("closed") is True:
                info.setdefault("closed_seen_minute", tick)
            elif observed.get("closed") is False:
                info.pop("closed_seen_minute", None)
        elif current.get("list_complete"):
            info.setdefault("missing_since", tick)
        next_rows[cid] = info
    if old != next_rows:
        put(db, KEY, next_rows)


def validate(cid, tokens, rows):
    """Require both exact public token IDs, both resolved flags and complementary binary payouts."""
    by_token = {}
    names = set()
    for row in rows:
        token = row.get("token_id")
        name = row.get("outcome")
        if (
            row.get("condition_id") != cid
            or row.get("resolved") is not True
            or token not in tokens
            or token in by_token
            or not isinstance(name, str)
            or not name.strip()
            or name.casefold() in names
        ):
            return None
        try:
            price = Decimal(str(row.get("final_price")))
        except (ValueError, InvalidOperation):
            return None
        if not price.is_finite() or price not in (0, 1):
            return None
        names.add(name.casefold())
        by_token[token] = {
            "condition_id": cid,
            "token_id": token,
            "outcome": name,
            "resolved": True,
            "final_price": int(price),
        }
    if len(by_token) != 2 or sum(r["final_price"] for r in by_token.values()) != 1:
        return None
    pair = [by_token[t] for t in tokens]
    if names == {"yes", "no"} and pair[0]["outcome"].casefold() != "yes":
        return None
    return pair


def receipt_path(home, cid):
    if not capture.ID.fullmatch(cid):
        raise ValueError("invalid condition ID")
    return home / "settlements" / (cid + ".json")


def seal(path, data):
    # A crash before link() leaves the target absent, and an existing receipt
    # remains immutable across retries and concurrent readers.
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".outcome-", delete=False, mode="w"
    ) as f:
        temp = Path(f.name)
        try:
            json.dump(data, f, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(temp, path)
            except FileExistsError:
                existing = service.load(path, {})
                if any(
                    existing.get(k) != data[k]
                    for k in ("condition_id", "yes_payout", "tokens")
                ):
                    raise ValueError("conflicting sealed outcome")
        finally:
            temp.unlink(missing_ok=True)


def sealed_events(home, state, tick, tokens, *, track_fills=False):
    """Apply only in or after the first locally observed minute; late discovery is never backdated."""
    begin = tick * MINUTE
    out = []
    for cid in sorted(needed(state, track_fills=track_fills)):
        r = service.load(receipt_path(home, cid), None)
        if r is None or r["observed_ms"] >= begin + MINUTE:
            continue
        if (
            r["condition_id"] != cid
            or r["tokens"] != tokens.get(cid)
            or validate(cid, r["tokens"], r["data"]) != r["data"]
            or r["yes_payout"] != r["data"][0]["final_price"]
        ):
            raise ValueError("settlement receipt does not match held outcome")
        out.append(
            dict(
                kind="settle",
                cid=cid,
                yes_payout=r["yes_payout"],
                ts_ms=max(begin, r["observed_ms"]),
                observed_ms=r["observed_ms"],
                source=SOURCE,
            )
        )
    return sorted(out, key=lambda e: (e["ts_ms"], e["cid"]))


def request(ids):
    # Match public pmlab.dataapi.resolutions' batch and route. No retries, cache or account fields.
    if not 0 < len(ids) <= 10 or any(not capture.ID.fullmatch(cid) for cid in ids):
        raise ValueError("invalid resolution batch")
    with closing(HTTPSConnection("data-api.polymarket.com", timeout=6)) as conn:
        sent = capture.ms()
        conn.request(
            "GET",
            "/v2/tokens?" + urlencode({"condition": ",".join(ids)}),
            headers={
                "User-Agent": "polymarket-lab/public-settlement",
                "Accept": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise capture.Failure(
                "tokens",
                "http_" + str(response.status),
                fetch.retry_after(
                    {"Retry-After": response.getheader("Retry-After", "90")},
                    time.time(),
                )
                if response.status == 429
                else 0,
            )
        body = response.read(1_000_001)
        received = capture.ms()
        if len(body) > 1_000_000:
            raise ValueError("resolution response exceeds limit")
        return json.loads(body)["data"], sent, received, sha256(body).hexdigest()


def blocked(root, home, store, now):
    if (home / "STOP").exists() or not (home / "campaign.json").is_file():
        return "campaign_paused"
    if any(
        p.exists()
        for p in (
            store / "refused.json",
            root / "refused.json",
            root / "trades/refused.json",
        )
    ):
        return "refused"
    if any(
        now < service.load(p, {}).get("until", 0)
        for p in (root / "rate.json", root / "trades/retry.json", store / "retry.json")
    ):
        return "rate_limited"
    if fetch.exclusion_until(now, safety=60):
        return "protected_macro_window"


def poll(root=capture.ROOT):
    home = root / "quoter"
    store = home / "settlements"
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (store / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        now = time.time()
        status = store / "status.json"
        requests = 0

        def finish(state, **extra):
            write_json(
                status,
                dict(state=state, requests_this_run=requests, at=time.time(), **extra),
            )

        why = blocked(root, home, store, now)
        if why:
            return finish(why)
        database = home / "paper.sqlite"
        if not database.exists():
            return finish("no_account")
        markets = {}
        for strategy in ("A", *STRATEGIES):
            path = account_home(home, strategy) / "paper.sqlite"
            if not path.exists():
                continue
            with closing(
                sqlite3.connect(
                    path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2
                )
            ) as db:
                for cid, observation in get(db, KEY, {}).items():
                    prior = markets.get(cid, {})
                    if prior and prior["tokens"] != observation["tokens"]:
                        raise ValueError("variant settlement identities disagree")
                    markets[cid] = {**prior, **observation}
        last = service.load(store / "attempts.json", {})
        due = {
            cid: m
            for cid, m in markets.items()
            if not receipt_path(home, cid).exists()
            and (
                "closed_seen_minute" in m
                or (
                    "missing_since" in m
                    and m.get("end_ms") is not None
                    and m["end_ms"] <= now * 1000
                )
            )
        }
        ids = sorted(
            (cid for cid in due if now - last.get(cid, 0) >= INTERVAL),
            key=lambda cid: (last.get(cid, 0), cid),
        )[:10]
        if not ids:
            return finish("waiting", tracked=len(markets), due=len(due))
        if (
            service.bytes_used() >= RECORDER_STOP
            or service.shutil.disk_usage(root).free < 2_000_000_000
        ):
            return finish("disk_guard", due=len(due))
        with closing(fetch.connection()) as db:
            try:
                fetch.reserve(db, "c13-settlement")
                why = blocked(root, home, store, time.time())
                if why:
                    return finish(why)
                # Persist the per-ID lower bound before HTTP, including crashes and unresolved replies.
                recent = {cid: ts for cid, ts in last.items() if cid in markets}
                recent.update(dict.fromkeys(ids, time.time()))
                write_json(store / "attempts.json", recent)
                requests = 1
                data, sent, received, digest = request(ids)
                if received < sent:
                    raise ValueError("local response time went backwards")
                by_id = defaultdict(list)
                if not isinstance(data, list):
                    raise ValueError("invalid resolution response")
                for row in data:
                    if not isinstance(row, dict) or row.get("condition_id") not in ids:
                        raise ValueError("response condition was not requested")
                    by_id[row["condition_id"]].append(row)
                confirmed = 0
                for cid in ids:
                    pair = due[cid]["tokens"]
                    verified = validate(cid, pair, by_id[cid])
                    if verified is None:
                        continue
                    seal(
                        receipt_path(home, cid),
                        dict(
                            source=SOURCE,
                            condition_id=cid,
                            tokens=pair,
                            data=verified,
                            yes_payout=verified[0]["final_price"],
                            sent_ms=sent,
                            observed_ms=received,
                            response_sha256=digest,
                        ),
                    )
                    confirmed += 1
                finish("checked", queried=len(ids), confirmed=confirmed)
            except capture.Failure as e:
                if e.reason in ("http_401", "http_403"):
                    write_json(
                        store / "refused.json", dict(reason=e.reason, at=time.time())
                    )
                    if e.reason == "http_403":
                        fetch.refusal(db, 403, {})
                if e.reason == "http_429":
                    wait = max(90, e.retry)
                    write_json(store / "retry.json", dict(until=time.time() + wait))
                    fetch.refusal(db, 429, {"Retry-After": str(wait)})
                finish("incomplete", reason=e.reason)
            except (
                OSError,
                HTTPException,
                ValueError,
                KeyError,
                TypeError,
                fetch.EvidenceError,
            ) as exc:
                finish("incomplete", reason=str(exc)[:160])


def arm():
    home = capture.ROOT / "quoter"
    store = home / "settlements"
    store.mkdir(exist_ok=True, parents=True, mode=0o700)
    p = store / "poll.plist"
    p.write_bytes(
        plistlib.dumps(
            dict(
                Label=LABEL,
                ProgramArguments=[
                    sys.executable,
                    "-m",
                    "latency.rewards.quoter_settlement",
                    "poll",
                ],
                WorkingDirectory=str(capture.ROOT.parents[2]),
                RunAtLoad=True,
                StartInterval=INTERVAL,
                ProcessType="Background",
                Nice=12,
                Umask=0o077,
                StandardOutPath=str(store / "service.out"),
                StandardErrorPath=str(store / "service.err"),
            )
        )
    )
    login = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    login.parent.mkdir(parents=True, exist_ok=True)
    if not login.exists() and not login.is_symlink():
        login.symlink_to(p)
    if login.resolve() != p.resolve():
        raise ValueError("existing agent target differs")
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(p)], check=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("arm", "poll"))
    if parser.parse_args().action == "arm":
        arm()
    else:
        poll()
