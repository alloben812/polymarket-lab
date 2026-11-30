"""C-13 half-minute public order-book probe; at most one read-only batch per UTC minute."""

import argparse
import fcntl
import json
import math
import os
import plistlib
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import zstandard

from latency.disk_policy import RECORDER_STOP
from latency.run import write_json
from . import capture, service
from .formula import levels, SCALE
from .quoter_store import unpack
from .quoter_variants import STRATEGIES, account_home

ROOT = capture.ROOT
LABEL = "lab.polymarket.rewards-quoter-sample"
MINUTE = 60_000
START_MS = 29_000
SAMPLE_MS = 30_000


def receipt_path(home, tick):
    return home / "samples" / f"{tick}.json.zst"


def read_receipt(home, tick):
    p = receipt_path(home, tick)
    if not p.exists():
        return None
    obj = json.loads(
        zstandard.ZstdDecompressor().decompress(
            p.read_bytes(), max_output_size=24_000_000
        )
    )
    if obj["minute"] != tick or obj["scheduled_ms"] != tick * MINUTE + SAMPLE_MS:
        raise ValueError("invalid half-minute probe seal")
    return obj


def read_sample(home, tick):
    r = read_receipt(home, tick)
    if not r or r["status"] not in ("complete", "partial"):
        return {}
    at = r["received_ms"]
    sent = r["sent_ms"]
    target = r["scheduled_ms"]
    if not (tick * MINUTE + START_MS <= sent <= at <= target):
        return {}
    return {
        cid: dict(
            **pair, book_ms=at, sent_ms=sent, scheduled_ms=target, age_ms=target - at
        )
        for cid, pair in r["markets"].items()
    }


def account_decision(home, tick):
    path = home / "paper.sqlite"
    if not path.exists():
        return None
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.1)
    try:
        row = db.execute(
            "SELECT observed_ms,payload FROM decisions WHERE minute=?", (tick,)
        ).fetchone()
    finally:
        db.close()
    if row is None:
        return None
    stamp, blob = row
    selected = unpack(blob)
    if stamp >= tick * MINUTE or selected["evaluated_ms"] >= tick * MINUTE:
        return []
    return [
        r
        for r in selected["rows"]
        if r.get("selected", True) and r.get("eligible", False)
    ]


def decision(home, tick):
    # Use the existing one-request claim for the union; keep account-level caps.
    union = {}
    available = False
    for name in ("A", *STRATEGIES):
        rows = account_decision(account_home(home, name), tick)
        if rows is None:
            continue
        available = True
        if len(rows) > 10:
            raise ValueError("more than ten decided markets in one strategy")
        for row in rows:
            cid = row["cid"]
            if cid in union and union[cid]["tokens"] != row["tokens"]:
                raise ValueError("variant token identities disagree")
            union[cid] = row
    return list(union.values()) if available else None


def disk_ok(root):
    return (
        service.bytes_used() < RECORDER_STOP
        and shutil.disk_usage(root).free >= 2_000_000_000
    )


def guard(root, tick, t):
    home = root / "quoter"
    if any(p.exists() for p in [root / "STOP", home / "STOP", home / "sample-STOP"]):
        return "operator_stop"
    if (root / "refused.json").exists() or service.load(root / "status.json", {}).get(
        "state"
    ) == "refused":
        return "clob_refused"
    if service.exclusion_until(t, safety=10):
        return "protected_macro_window"
    rate = service.load(root / "rate.json", {})
    if t < rate.get("until", 0):
        return "shared_rate_pause"
    # Match the C-12 rate reduction: one slot in N after an N-fold backoff.
    divisor = max(
        1, math.ceil(rate.get("gap", capture.DEFAULT_GAP) / capture.DEFAULT_GAP)
    )
    if tick % divisor:
        return "shared_reduced_rate"
    plan = service.load(home / "campaign.json", {})
    if (
        not plan
        or tick < plan["start_minute"]
        or tick >= plan.get("end_minute", math.inf)
    ):
        return "outside_campaign"
    return None


def tokens(rows):
    if len(rows) > 30:
        raise ValueError("more than thirty distinct markets in one probe")
    mapping = {}
    for row in rows:
        cid = row["cid"]
        pair = row["tokens"]
        if not capture.ID.fullmatch(cid) or len(pair) != 2 or len(set(pair)) != 2:
            raise ValueError("bad selection identity")
        for side, token in enumerate(pair):
            if not capture.ASSET.fullmatch(token) or token in mapping:
                raise ValueError("duplicate or invalid token")
            mapping[token] = (cid, side)
    return mapping


def pair_books(raw, mapping, cutoff):
    if not isinstance(raw, list):
        raise ValueError("invalid response")
    found = {}
    bad = set()
    for book in raw:
        token = book.get("asset_id")
        if token not in mapping:
            raise ValueError("foreign token")
        cid, side = mapping[token]
        if token in found or cid != book.get("market"):
            bad.add(cid)
            continue
        try:
            reported = int(book["timestamp"])
            if reported > cutoff or reported <= 0:
                raise ValueError("invalid exchange time")
            found[token] = capture.book(book)
        except (TypeError, ValueError, KeyError):
            bad.add(cid)
    pairs = {}
    by_market = {}
    for token, (cid, side) in mapping.items():
        by_market.setdefault(cid, [None, None])[side] = found.get(token)
    for cid, (yes, no) in by_market.items():
        if not yes or not no or cid in bad:
            continue
        try:
            yb, ya = max(levels(yes, "bids")), min(levels(yes, "asks"))
            nb, na = max(levels(no, "bids")), min(levels(no, "asks"))
            if yb >= ya or (SCALE - ya, SCALE - yb) != (nb, na):
                continue
            tick = round(float(yes["tick_size"]) * SCALE)
            if (
                not 0 < tick < SCALE
                or tick != round(float(no["tick_size"]) * SCALE)
                or yb % tick
                or ya % tick
            ):
                continue
            pairs[cid] = {
                "yes_book": yes,
                "no_book": no,
                "mid": (yb + ya) / (2 * SCALE),
            }
        except (TypeError, ValueError, KeyError, ZeroDivisionError):
            continue
    return pairs


def seal(home, doc):
    p = receipt_path(home, doc["minute"])
    blob = zstandard.ZstdCompressor(level=3, write_checksum=True).compress(
        json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    )
    tmp = p.with_suffix(".open")
    tmp.write_bytes(blob)
    os.replace(tmp, p)
    write_json(
        home / "sample-status.json", {k: v for k, v in doc.items() if k != "markets"}
    )
    return doc


def probe(
    root, tick, *, now=capture.ms, sleep=time.sleep, client=None, check_disk=disk_ok
):
    home = root / "quoter"
    sampledir = home / "samples"
    sampledir.mkdir(parents=True, exist_ok=True, mode=0o700)
    hit = read_receipt(home, tick)
    if hit:
        return hit
    scheduled = tick * MINUTE + SAMPLE_MS
    doc = dict(
        minute=tick,
        scheduled_ms=scheduled,
        planned_send_ms=tick * MINUTE + START_MS,
        requested_markets=0,
        requested_tokens=0,
        valid_pairs=0,
        sent_ms=None,
        received_ms=None,
        age_ms=None,
        attempted=False,
        markets={},
    )

    def finish(reason):
        doc["status"] = reason
        doc["finished_ms"] = now()
        return seal(home, doc)

    if now() // MINUTE != tick or now() >= scheduled:
        return finish("missed_deadline")
    why = guard(root, tick, now() / 1000)
    if why:
        return finish(why)
    rows = decision(home, tick)
    if rows is None:
        return finish("no_decision")
    if not rows:
        return finish("empty_roster")
    mapping = tokens(rows)
    doc.update(requested_markets=len(rows), requested_tokens=len(mapping))
    if not check_disk(root):
        return finish("disk_guard")
    sleep(max(0, (doc["planned_send_ms"] - now()) / 1000))
    why = guard(root, tick, now() / 1000)
    if why:
        return finish(why)
    if not doc["planned_send_ms"] <= now() < scheduled:
        return finish("missed_deadline")
    # The independent C-12 process can start at most 100 requests/10s across all its endpoints.
    # This service adds at most one /books batch per 60s, versus the registered 500/10s /books limit.
    # Claim before sending so even a crash inside the HTTP request cannot result in a second attempt.
    claim = sampledir / f"{tick}.claim"
    try:
        with claim.open("x") as f:
            f.write(str(now()))
    except FileExistsError:
        return finish("previous_attempt_without_receipt")
    if client is None:
        client = capture.Client()
    doc["attempted"] = True
    doc["request_attempt_ms"] = now()
    try:
        raw, sent, received = client.request(
            "books", scheduled / 1000, body=[{"token_id": token} for token in mapping]
        )
        doc.update(sent_ms=sent, received_ms=received, age_ms=scheduled - received)
        if not doc["planned_send_ms"] <= sent <= received <= scheduled:
            return finish("late_response")
        pairs = pair_books(raw, mapping, received)
        doc.update(markets=pairs, valid_pairs=len(pairs))
        return finish("complete" if len(pairs) == len(rows) else "partial")
    except capture.Failure as err:
        if err.reason in ("http_401", "http_403", "http_429"):
            service.respect_refusal(root, err)
        return finish(err.reason)
    except (ValueError, KeyError, TypeError):
        return finish("invalid_response")


def run(root=ROOT):
    home = root / "quoter"
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    client = capture.Client()
    with (home / "sample.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while not (home / "STOP").exists() and not (home / "sample-STOP").exists():
            now = capture.ms()
            tick = now // MINUTE
            start = tick * MINUTE + 24_000
            if now < start:
                time.sleep(min(2, (start - now) / 1000))
                continue
            if (
                now < tick * MINUTE + SAMPLE_MS
                and not receipt_path(home, tick).exists()
            ):
                try:
                    probe(root, tick, client=client)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    write_json(
                        home / "sample-error.json",
                        dict(
                            minute=tick, at_ms=capture.ms(), reason=type(exc).__name__
                        ),
                    )
            time.sleep(
                max(0.01, min(3, ((tick + 1) * MINUTE + 24_000 - capture.ms()) / 1000))
            )


def arm(root=ROOT):
    home = root / "quoter"
    home.mkdir(exist_ok=True, parents=True, mode=0o700)
    plist = home / "sample-service.plist"
    plist.write_bytes(
        plistlib.dumps(
            dict(
                Label=LABEL,
                ProgramArguments=[
                    sys.executable,
                    "-m",
                    "latency.rewards.quoter_probe",
                    "run",
                ],
                WorkingDirectory=str(ROOT.parents[2]),
                RunAtLoad=True,
                KeepAlive={"SuccessfulExit": False},
                ThrottleInterval=10,
                Umask=0o077,
                StandardOutPath=str(home / "sample.out"),
                StandardErrorPath=str(home / "sample.err"),
            )
        )
    )
    login = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if not login.exists() and not login.is_symlink():
        login.symlink_to(plist)
    if login.resolve() != plist.resolve():
        raise RuntimeError("launchd label points elsewhere")
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["arm", "run", "status"])
    action = parser.parse_args().action
    if action == "arm":
        arm()
    elif action == "run":
        run()
    else:
        print(
            json.dumps(service.load(ROOT / "quoter/sample-status.json", {}), indent=2)
        )
