"""Offline comparison of the November 30 cloud reward listing and local /current pages."""

import csv
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import io
import json
import subprocess

from latency.rewards.capture import ROOT, records

TABLE = "316889b:studies/gaps/rewards_yield_map/candidate_markets.csv"
DIGEST = "76b27375d8bc3ad1f3f3bcd2efd82e3aa0ae8c5361e85b40bec55e8e428e239b"
START = datetime.fromisoformat("2026-11-30T20:49:19+00:00")
END = datetime.fromisoformat("2026-11-30T20:53:52+00:00")


def compare(root=ROOT):
    raw = subprocess.check_output(["git", "show", TABLE], cwd=ROOT.parents[2])
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("unexpected candidate list")
    reference = {}
    for row in csv.DictReader(io.StringIO(raw.decode())):
        cid = row["condition_id"]
        if cid in reference:
            raise ValueError("duplicate cloud market")
        reference[cid] = Decimal(row["pool_usd_day_30_nov"])
    start, end = int(START.timestamp()) * 1000, int(END.timestamp()) * 1000
    minutes, differences = [], {}
    for tick in range(start // 60000, end // 60000 + 1):
        seen = {}
        path = root / "minutes" / f"{tick}.jsonl.zst"
        with records(path, skip_books=True) as rows:
            for page in rows:
                if page["type"] != "current" or not (
                    start <= page["sent_ms"] <= page["received_ms"] <= end
                ):
                    continue
                for market in page["configs"]:
                    cid = market["condition_id"]
                    if cid in reference:
                        seen.setdefault(cid, set()).add(
                            Decimal(str(market["total_daily_rate"]))
                        )
        if not seen:
            continue
        matched = sum(rates == {reference[cid]} for cid, rates in seen.items())
        conflict = sum(len(rates) != 1 for rates in seen.values())
        for cid, rates in seen.items():
            if len(rates) == 1 and rates != {reference[cid]}:
                differences.setdefault(cid, {})[str(tick)] = str(next(iter(rates)))
        minutes.append(
            dict(
                minute=tick,
                compared=len(seen) - conflict,
                matched=matched,
                conflict=conflict,
                missing=len(reference) - len(seen),
                input_sha256=sha256(path.read_bytes()).hexdigest(),
            )
        )
    return dict(
        cloud_sha256=DIGEST,
        markets=len(reference),
        minutes=minutes,
        differing_markets={
            cid: {"cloud": str(reference[cid]), "local": rates}
            for cid, rates in sorted(differences.items())
        },
    )


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
