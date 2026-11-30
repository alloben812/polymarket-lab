"""Download PendulumFlow V3.1 'earnings' hour files (HF chitoyuuri/polymarket-l2-v3-1-archive, CC BY-NC: research use
only) for the hours around each market's T_edgar. Post-hoc attack data (book check of the fill rule)."""
from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import analyze as A

OUT = A.D / "l2"
OUT.mkdir(exist_ok=True)
BASE = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1"


def hours_needed():
    files = A.load_edgar()
    hs = set()
    for e in A.market_rows():
        m = e["markets"][0]
        te = A.edgar_time(e["slug"].split("-")[0], m["endDate"], files)
        if te is None:
            continue
        for dt in (-3600, -1800, 0, 900):
            h = datetime.fromtimestamp(te + dt, timezone.utc).replace(minute=0, second=0, microsecond=0)
            if datetime(2026, 8, 18, 6, tzinfo=timezone.utc) <= h <= datetime(2026, 11, 26, 20, tzinfo=timezone.utc):
                hs.add(h)
    return sorted(hs, reverse=True)


def main():
    hs = hours_needed()
    print("hours", len(hs), flush=True)
    for i, h in enumerate(hs):
        name = h.strftime("%Y-%m-%dT%H") + ".earnings.parquet"
        f = OUT / name
        if f.exists() and f.stat().st_size > 1000:
            continue
        url = f"{BASE}/{h:%Y-%m-%d}/{h:%H}/{name}"
        r = subprocess.run(["curl", "-sL", "--max-time", "120", "-o", str(f), "-w", "%{http_code}", url], capture_output=True, text=True)
        if r.stdout != "200":
            print("ERR", name, r.stdout, flush=True)
            f.unlink(missing_ok=True)
        if i % 50 == 0:
            print(i, name, time.strftime("%H:%M:%S"), flush=True)
        time.sleep(0.3)


if __name__ == "__main__":
    main()
