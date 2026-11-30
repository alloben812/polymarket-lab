"""Live latency of public feeds (no outcome statistic): how soon after its own timestamp does a filing / release
become readable by a program polling from this sandbox?

- EDGAR "current events" Atom feed (8-K), polled every 3 s (10 s in the first 8 minutes of the run): first-seen time vs the entry's acceptance time.
- data.sec.gov submissions JSON: for each new 8-K seen in the Atom feed, one fetch right away to see whether the
  per-company JSON already lists it (and, if not, one retry 60 s later).
- PR Newswire earnings RSS, polled every 30 s: first-seen vs pubDate.

Output: data/gaps_earnings/live/feeds.jsonl (one line per first sighting). Runs for --minutes and exits.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = "pmlab-research contact@example.org"
OUT = Path("/home/user/polymarket-lab/data/gaps_earnings/live")
OUT.mkdir(parents=True, exist_ok=True)
ATOM = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&company=&dateb=&owner=include&count=100&output=atom"
PRN = "https://www.prnewswire.com/rss/financial-services-latest-news/earnings-list.rss"


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def log(rec: dict) -> None:
    with open(OUT / "feeds.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=75)
    a = ap.parse_args()
    t_end = time.time() + a.minutes * 60
    seen_atom: set[str] = set()
    seen_prn: set[str] = set()
    pending_sub: list[tuple[float, str, str, float]] = []  # (due, cik, accession, acc_ts)
    first = True
    first_prn = True
    next_prn = 0.0
    while time.time() < t_end:
        now = time.time()
        try:
            x = fetch(ATOM)
            for ent in re.findall(r"<entry>(.*?)</entry>", x, re.S):
                acc = re.search(r"accession-number=([0-9-]+)|<id>urn:tag:sec.gov,2008:accession-number=([0-9-]+)</id>", ent)
                accn = (acc.group(1) or acc.group(2)) if acc else None
                upd = re.search(r"<updated>(.*?)</updated>", ent)
                title = re.search(r"<title>(.*?)</title>", ent, re.S)
                cikm = re.search(r"/data/(\d+)/", ent) or re.search(r"\((\d{10})\)", ent)
                if not accn or accn in seen_atom:
                    continue
                seen_atom.add(accn)
                ts = datetime.fromisoformat(upd.group(1)).timestamp() if upd else None
                items = re.findall(r"Item (\d+\.\d+)", ent)
                rec = {"src": "edgar_atom", "acc": accn, "title": title.group(1).strip() if title else "", "items": items,
                       "acc_ts": ts, "seen": now, "baseline": first}
                log(rec)
                if not first and cikm and ts:
                    pending_sub.append((now, cikm.group(1), accn, ts))
            first = False
        except Exception as e:  # noqa: BLE001
            log({"src": "edgar_atom", "error": str(e)[:200], "seen": now})
        # submissions JSON checks
        keep = []
        for due, cik, accn, ts in pending_sub:
            if time.time() < due:
                keep.append((due, cik, accn, ts))
                continue
            try:
                j = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"))
                accs = j.get("filings", {}).get("recent", {}).get("accessionNumber", [])
                ok = accn in accs
                log({"src": "edgar_submissions", "acc": accn, "acc_ts": ts, "checked": time.time(), "present": ok})
                if not ok and time.time() - ts < 900:
                    keep.append((time.time() + 60, cik, accn, ts))
            except Exception as e:  # noqa: BLE001
                log({"src": "edgar_submissions", "acc": accn, "error": str(e)[:200]})
            time.sleep(0.2)
        pending_sub = keep[:30]
        if time.time() >= next_prn:
            try:
                x = fetch(PRN)
                for it in re.findall(r"<item>(.*?)</item>", x, re.S):
                    g = re.search(r"<guid>(.*?)</guid>", it)
                    pd = re.search(r"<pubDate>(.*?)</pubDate>", it)
                    tt = re.search(r"<title>(.*?)</title>", it, re.S)
                    if not g or g.group(1) in seen_prn:
                        continue
                    seen_prn.add(g.group(1))
                    ts = parsedate_to_datetime(pd.group(1)).timestamp() if pd else None
                    log({"src": "prn_rss", "guid": g.group(1), "title": tt.group(1)[:120] if tt else "", "pub_ts": ts,
                         "seen": time.time(), "baseline": first_prn})
                first_prn = False
            except Exception as e:  # noqa: BLE001
                log({"src": "prn_rss", "error": str(e)[:200], "seen": time.time()})
            next_prn = time.time() + 30
        time.sleep(max(0.0, 3 - (time.time() - now)))


if __name__ == "__main__":
    main()
