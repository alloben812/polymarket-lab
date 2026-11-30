"""Fetch rule metadata and provable lower bounds on recent turnover; no prices or outcomes are saved."""

import argparse
from datetime import datetime, timezone, timedelta
import gzip
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "data" / "census"
HOST = "https://gamma-api.polymarket.com"
UA = "release-timing-probe/1.0 (research)"
# Measured trades predate their HTTP reply. Finish before end or the bound is invalid.
END = datetime(2026, 11, 30, 15, tzinfo=timezone.utc)
START = END - timedelta(days=30)
FLOOR = 25000


def get(path):
    with urlopen(
        Request(HOST + path, headers={"User-Agent": UA, "Accept": "application/json"}),
        timeout=30,
    ) as response:
        return json.load(response)


def preflight(api_path):
    if datetime.now(timezone.utc) >= END:
        raise ValueError("fixed snapshot interval has ended; use the saved evidence")
    ROOT.mkdir(parents=True, exist_ok=True)
    # Check dated robots policy again on replay; a refusal is final for this run.
    try:
        with urlopen(
            Request(HOST + "/robots.txt", headers={"User-Agent": UA}), timeout=10
        ) as response:
            robots = RobotFileParser()
            robots.parse(response.read().decode().splitlines())
            if not robots.can_fetch(UA, HOST + api_path):
                raise RuntimeError("Gamma robots excludes metadata endpoint")
    except HTTPError as exc:
        if exc.code != 404:
            raise


def snapshot():
    preflight("/markets/keyset")
    for closed in ("false", "true"):
        path = ROOT / f"markets-{closed}.jsonl.gz"
        if path.exists():
            continue
        tmp = path.with_suffix(".partial.gz")
        cursor = None
        pages = rows = 0
        with gzip.open(tmp, "wt") as out:
            while True:
                time.sleep(2.1)
                params = {
                    "limit": 100,
                    "order": "id" if closed == "false" else "volumeNum,id",
                    "ascending": "true" if closed == "false" else "false",
                    "closed": closed,
                    "start_date_min": START.isoformat(),
                    "volume_num_min": FLOOR,
                }
                if cursor:
                    params["after_cursor"] = cursor
                body = get("/markets/keyset?" + urlencode(params))
                if datetime.now(timezone.utc) >= END:
                    raise ValueError(
                        "capture extended beyond the predeclared accounting interval"
                    )
                for market in body["markets"]:
                    if (
                        datetime.fromisoformat(
                            market["createdAt"].replace("Z", "+00:00")
                        )
                        < START
                    ):
                        continue
                    events = market.get("events") or []
                    if not events:
                        continue
                    event = events[0]
                    row = {
                        key: market.get(key)
                        for key in (
                            "conditionId",
                            "id",
                            "question",
                            "slug",
                            "volumeNum",
                            "createdAt",
                            "sportsMarketType",
                            "description",
                            "resolutionSource",
                            "closed",
                        )
                    }
                    row["event"] = {
                        key: event.get(key)
                        for key in ("id", "slug", "title", "resolutionSource")
                    }
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    rows += 1
                pages += 1
                nxt = body.get("next_cursor")
                if not nxt:
                    break
                if nxt == cursor:
                    raise RuntimeError("repeated cursor")
                cursor = nxt
        tmp.replace(path)
        print(f"closed={closed}, pages={pages}, markets={rows}", flush=True)


def open_month():
    """Discover older open events separately, without interpreting Gamma's 1mo as 30 days."""
    path = ROOT / "open-one-month.jsonl.gz"
    if path.exists():
        return
    preflight("/events/keyset")
    cursor = None
    seen = set()
    tmp = path.with_suffix(".partial.gz")
    with gzip.open(tmp, "wt") as out:
        while True:
            time.sleep(2.1)
            params = {
                "closed": "false",
                "limit": 20,
                "order": "volume1mo",
                "ascending": "false",
            }
            if cursor:
                params["after_cursor"] = cursor
            body = get("/events/keyset?" + urlencode(params))
            if datetime.now(timezone.utc) >= END:
                raise ValueError("snapshot interval ended")
            hit_floor = False
            for event in body["events"]:
                if (event.get("volume1mo") or 0) < 250000:
                    hit_floor = True
                    continue
                if event["id"] in seen:
                    continue
                seen.add(event["id"])
                row = {
                    key: event.get(key)
                    for key in (
                        "id",
                        "slug",
                        "title",
                        "startDate",
                        "endDate",
                        "volume1mo",
                        "updatedAt",
                    )
                }
                row["tags"] = [t["slug"] for t in event.get("tags", [])]
                markets = event.get("markets") or []
                row["rules"] = markets[0].get("description") if markets else None
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
            nxt = body.get("next_cursor")
            if not nxt or hit_floor:
                break
            if nxt == cursor:
                raise RuntimeError("repeated cursor")
            cursor = nxt
    tmp.replace(path)
    print(f"{len(seen)} open events with volume1mo >= 250000")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "cohort", choices=["young", "open-month"], default="young", nargs="?"
    )
    args = parser.parse_args()
    if args.cohort == "young":
        snapshot()
    else:
        open_month()
