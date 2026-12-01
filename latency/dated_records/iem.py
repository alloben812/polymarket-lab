"""Observe IEM's November 2026 climate bulletins without conflating issue and observation clocks."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from html import unescape
import fcntl
import gzip
import json
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import sys
import time
from urllib.parse import urlencode, parse_qs, urlsplit

from .iem_http import ROOT, Reader, Paused, Refused, policy_file, utc
from latency.run import write_json
from latency.tape_sweep.fetch import exclusion_until

LABEL = "lab.polymarket.dated-records-iem"
END = "2026-12-05T00:00Z"
END_SECONDS = datetime.fromisoformat(END).timestamp()
FINAL = "2027-02-08T04:59Z"
FINAL_SECONDS = datetime.fromisoformat(FINAL).timestamp()
STA = "2026-11-27T00:00Z"
MONTH = "2026-11"
STATIONS = {
    "NYC": (
        "KOKX",
        "CENTRAL PARK NY",
        "Central Park NY",
        "same station name, finalized NOAA monthly table unverified",
    ),
    "SEW": (
        "KSEW",
        "SEATTLE WA WFO",
        "Seattle City Area",
        "candidate station; official Seattle City Area mapping unverified",
    ),
    "SEA": (
        "KSEW",
        "SEATTLE-TACOMA WA AIRPORT",
        "Seattle City Area",
        "separate airport control, unverified for contract",
    ),
}
PILS = tuple(k + s for k in ("CLM", "CLI", "CF6") for s in STATIONS)
GAMMA_RESPONSE_SHA = "fe48fa83cda112a9b59ca3bfe09a8697183b58704e319ebba879d487e0603033"
GAMMA_REQUEST_SHA = "a3666add2a3790292fe939a0d1349a97c409500d7059e7a2ef5f31e6b9f81136"


def freq(pil):
    if pil.startswith("CF6"):
        return 1800
    return 1200 if pil.endswith("SEA") else 300


def watch_plan(now, monthly_seen):
    if now >= FINAL_SECONDS:
        return {}
    if now < END_SECONDS:
        return {p: freq(p) for p in PILS}
    return {p: 3600 for p in PILS if p.startswith("CLM") and p not in monthly_seen}


def monthly_products(r):
    return {
        p
        for p, info in r.conn.execute(
            "SELECT pil,info FROM products WHERE pil LIKE 'CLM%'"
        )
        if (row := json.loads(info))["november"] and row["station_checked"]
    }


def verify_policy(r):
    if r.policy("refused"):
        raise Refused(r.policy("refused"))
    folder = r.root / "policy"
    now = time.time()
    if r.policy("reviewed") and now - float(r.policy("reviewed")) < 86400:
        return

    def read(name, path):
        note = folder / (name + ".json")
        if note.exists():
            n = json.loads(note.read_bytes())
            file = folder / ("robots.txt" if name == "robots" else name + ".html")
            if file.is_file() and now - n["received"] < 86400:
                body = file.read_bytes()
                if sha256(body).hexdigest() == n["sha256"]:
                    return body
        return policy_file(r, name, path)

    read("robots", "/robots.txt")
    html = read("disclaimer", "/disclaimer.php")
    words = " ".join(unescape(re.sub("<[^>]+>", " ", html.decode())).split()).lower()
    expected = "the materials found on this website are in the public domain and may be used freely by anyone for any lawful purpose"
    if expected not in words:
        raise Refused("IEM terms changed or unavailable; review required")
    r.set_policy("terms_receipt", sha256(html).hexdigest())
    r.set_policy("reviewed", now)


def instant(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("missing UTC offset")
    return t.timestamp()


def parse_row(pil, r):
    raw = r["data"]
    issued = instant(r["utcvalid"])
    office, expected, rule, link = STATIONS[pil[-3:]]
    if (
        r["cccc"] != office
        or not re.fullmatch(r"[A-Z]{4}\d{2}", r["ttaaii"])
        or not re.search("^" + pil + r"\s*$", raw, re.M)
    ):
        raise ValueError("bulletin identity differs from the requested PIL")
    cli = pil.startswith("CLI")
    cf = pil.startswith("CF6")
    if cf:
        n = re.search(r"^[ \t]*STATION:[ \t]*([^\n]+)", raw, re.M)
        month = re.search(r"^[ \t]*MONTH:[ \t]*([A-Z]+)\s*$", raw, re.M)
        year = re.search(r"^[ \t]*YEAR:[ \t]*(\d{4})\s*$", raw, re.M)
        station = n[1].strip() if n else None
        period = f"{month[1]} {year[1]}" if month and year else None
        value = re.search(r"\bTOTAL FOR MONTH:\s*(T|M|MM|\d+(?:\.\d+)?)(?=\s|$)", raw)
    else:
        head = re.search(
            r"\.\.\.THE\s+(.+?)\s+CLIMATE SUMMARY FOR\s+(?:THE MONTH OF\s+)?([A-Z]+\s+(?:\d{1,2}\s+)?\d{4})",
            raw,
            re.S,
        )
        station = " ".join(head[1].split()) if head else None
        period = " ".join(head[2].split()) if head else None
        # Isolate the precipitation section so the similarly named snowfall totals never match.
        sect = re.search(
            r"^PRECIPITATION \(IN(?:CHES)?\)[^\n]*\n(.*?)(?=\n[A-Z][A-Z ]+\s*\(|\n\s*\n|\Z)",
            raw,
            re.M | re.S,
        )
        label = r"MONTH TO DATE" if cli else "TOTALS"
        value = (
            re.search(
                r"^\s*" + label + r"\s+(MM|M|T|\d+(?:\.\d+)?)(?=\s|$)", sect[1], re.M
            )
            if sect
            else None
        )
    canon = " ".join(raw.splitlines()[:4])
    header = (
        f"{datetime.fromtimestamp(issued, UTC):%Y%m%d%H%M}-{office}-{r['ttaaii']}-{pil}"
    )
    return dict(
        product_id=header,
        station=station,
        expected_station=expected,
        station_checked=station == expected,
        kind=pil[:3],
        pil=pil,
        issued_utc=utc(issued),
        decision_protocol_utc=utc(issued + 600),
        period=period,
        november=bool(
            period and period.startswith("NOVEMBER ") and period.endswith(" 2026")
        ),
        precip_inches=value[1] if value else None,
        value_status="trace"
        if value and value[1] == "T"
        else "missing"
        if not value or value[1] in ("M", "MM")
        else "numeric",
        correction=bool(
            re.search(r"\b(?:CORRECTED|CORRECTION|CC[A-Z])\b", canon + " " + raw[:500])
        ),
        station_rule=rule,
        station_relationship=link,
        official_finalization_confirmed=False,
    )


def schema(r):
    r.conn.executescript("""CREATE TABLE IF NOT EXISTS discovered(product_id TEXT PRIMARY KEY,first_seen REAL,source_sha TEXT);
        CREATE TABLE IF NOT EXISTS pilot_retry(pil TEXT PRIMARY KEY, until REAL);
        CREATE TABLE IF NOT EXISTS polls(id INTEGER PRIMARY KEY,pil TEXT,lo REAL,hi REAL,sent REAL,received REAL,generated REAL,body_sha TEXT,count INT,UNIQUE(pil,body_sha,sent));
    CREATE INDEX IF NOT EXISTS last_poll ON polls(pil,sent);
    CREATE TABLE IF NOT EXISTS membership(sha TEXT PRIMARY KEY,items TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS poll_members(poll INTEGER PRIMARY KEY,members_sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS products(product_id TEXT,sha TEXT,pil TEXT,seen REAL,last_seen REAL,poll INTEGER,lower_sent REAL,info TEXT,PRIMARY KEY(product_id,sha));""")


def ingest(r, pil, path, n, raw):
    if n["status"] != 200 or sha256(raw).hexdigest() != n["sha256"]:
        raise ValueError("incomplete search response")
    q = parse_qs(urlsplit(path).query)
    lo, hi = (instant(q[x][0]) for x in ("sts", "ets"))
    if q["awipsid"] != [pil]:
        raise ValueError("PIL query mismatch")
    data = json.loads(raw)
    rows = data["results"]
    generated = instant(data["generated_at"])
    if not isinstance(rows, list) or len(rows) >= 500:
        raise ValueError("search result missing or exceeds bounded query")
    prepared = []
    for row in rows:
        detail = parse_row(pil, row)
        issued = instant(detail["issued_utc"])
        if not lo <= issued <= hi:
            raise ValueError("issue outside search")
        blob = row["data"].encode()
        key = sha256(blob).hexdigest()
        prepared.append((detail, issued, blob, key))
    folder = r.root / "products"
    folder.mkdir(exist_ok=True)
    with r.conn:
        cur = r.conn.execute(
            "INSERT OR IGNORE INTO polls(pil,lo,hi,sent,received,generated,body_sha,count) VALUES(?,?,?,?,?,?,?,?)",
            (pil, lo, hi, n["sent"], n["received"], generated, n["sha256"], len(rows)),
        )
        poll = (
            cur.lastrowid
            if cur.rowcount
            else r.conn.execute(
                "SELECT id FROM polls WHERE pil=? AND body_sha=? AND sent=?",
                (pil, n["sha256"], n["sent"]),
            ).fetchone()[0]
        )
        members = json.dumps(
            sorted([detail["product_id"], key] for detail, _, _, key in prepared),
            separators=(",", ":"),
        )
        members_sha = sha256(members.encode()).hexdigest()
        r.conn.execute(
            "INSERT OR IGNORE INTO membership VALUES(?,?)", (members_sha, members)
        )
        r.conn.execute(
            "INSERT OR IGNORE INTO poll_members VALUES(?,?)", (poll, members_sha)
        )
        if not cur.rowcount:
            return
        new_text = False
        for detail, issued, blob, key in prepared:
            pid = detail["product_id"]
            old = r.conn.execute(
                "SELECT seen FROM products WHERE product_id=? AND sha=?", (pid, key)
            ).fetchone()
            if old and old[0] <= n["received"]:
                r.conn.execute(
                    "UPDATE products SET last_seen=MAX(last_seen,?) WHERE product_id=? AND sha=?",
                    (n["received"], pid, key),
                )
                continue
            new_text = True
            prev = r.conn.execute(
                "SELECT sent FROM polls JOIN poll_members pm ON pm.poll=polls.id WHERE pil=? AND received<=? AND lo<=? AND hi>=? ORDER BY received DESC LIMIT 1",
                (pil, n["sent"], issued, issued),
            ).fetchone()
            file = folder / (key + ".txt")
            if not file.exists():
                tmp = file.with_suffix(".writing")
                tmp.write_bytes(blob)
                tmp.replace(file)
            if sha256(file.read_bytes()).hexdigest() != key:
                raise ValueError("local product digest mismatch")
            r.conn.execute(
                "INSERT OR REPLACE INTO products VALUES(?,?,?,?,?,?,?,?)",
                (
                    pid,
                    key,
                    pil,
                    n["received"],
                    n["received"],
                    poll,
                    prev[0] if prev else None,
                    json.dumps(detail, sort_keys=True),
                ),
            )

        if new_text:
            folder = r.root / "first-responses"
            folder.mkdir(exist_ok=True)
            f = folder / (n["sha256"] + ".json.gz")
            if not f.exists():
                tmp = f.with_suffix(".new")
                tmp.write_bytes(gzip.compress(raw, mtime=0))
                tmp.replace(f)


def reparse(r):
    if r.policy("parser_version") == "2":
        return
    with r.conn:
        for pid, key, pil in r.conn.execute(
            "SELECT product_id,sha,pil FROM products"
        ).fetchall():
            t, cccc, head, part = pid.split("-")
            raw = (r.root / "products" / (key + ".txt")).read_bytes()
            if part != pil or sha256(raw).hexdigest() != key:
                raise ValueError("saved text identity changed")
            issued = datetime.strptime(t, "%Y%m%d%H%M").replace(tzinfo=UTC).isoformat()
            detail = parse_row(
                pil, dict(data=raw.decode(), cccc=cccc, ttaaii=head, utcvalid=issued)
            )
            r.conn.execute(
                "UPDATE products SET info=? WHERE product_id=? AND sha=?",
                (json.dumps(detail, sort_keys=True), pid, key),
            )
        r.conn.execute("INSERT OR REPLACE INTO policy VALUES('parser_version','2')")


def import_discovery(r):
    if r.policy("listing_ids_imported"):
        return
    with r.conn:
        for path in sorted(r.root.glob("sew-cccc-*.json")):
            n = json.loads(path.read_bytes())
            html = path.with_suffix(".html").read_bytes()
            if n["status"] != 200 or sha256(html).hexdigest() != n["sha256"]:
                raise ValueError("changed station discovery listing")
            for b in set(
                re.findall(
                    rb"pid=(\d{12}-KSEW-[A-Z]{4}\d{2}-(?:CLI|CLM|CF6)(?:SEA|SEW))", html
                )
            ):
                r.conn.execute(
                    """INSERT INTO discovered VALUES(?,?,?) ON CONFLICT(product_id) DO UPDATE
                    SET first_seen=excluded.first_seen,source_sha=excluded.source_sha WHERE excluded.first_seen<first_seen""",
                    (b.decode(), n["received"], n["sha256"]),
                )
        r.conn.execute(
            "INSERT OR REPLACE INTO policy VALUES('listing_ids_imported','1')"
        )


def product_rows(r):
    for (
        info,
        seen,
        key,
        sent,
        received,
        generated,
        lower,
        prior_rx,
        prior_generated,
        discovered,
    ) in r.conn.execute(
        """SELECT x.info,x.seen,x.sha,p.sent,p.received,p.generated,x.lower_sent,pr.received,pr.generated,d.first_seen
           FROM products x JOIN polls p ON p.id=x.poll LEFT JOIN discovered d ON d.product_id=x.product_id
           LEFT JOIN polls pr ON pr.pil=x.pil AND pr.sent=x.lower_sent
           ORDER BY x.seen,x.product_id,x.sha"""
    ):
        row = json.loads(info)
        row.update(
            text_sha256=key,
            first_seen_utc=utc(seen),
            first_text_seen_utc=utc(seen),
            first_id_seen_utc=utc(
                min(seen, discovered) if discovered is not None else seen
            ),
            first_poll_sent_utc=utc(sent),
            first_poll_received_utc=utc(received),
            first_poll_server_generated_utc=utc(generated),
            previous_poll_sent_utc=utc(lower) if lower is not None else None,
            previous_poll_received_utc=utc(prior_rx) if prior_rx is not None else None,
            previous_poll_server_generated_utc=utc(prior_generated)
            if prior_generated is not None
            else None,
            last_negative_snapshot_utc=utc(min(lower, prior_generated))
            if lower is not None and prior_generated is not None
            else None,
        )
        yield row


def baseline_files(root):
    files = []
    for note in sorted((root / "bootstrap").glob("*.json")):
        files.append(
            (json.loads(note.read_bytes()), note.stem, note.with_suffix(".raw"))
        )
    first = root / "first-list-receipt.json"
    if first.exists():
        files.append(
            (json.loads(first.read_bytes()), "CLINYC", root / "first-list.json")
        )
    return sorted(files, key=lambda v: v[0]["received"])


def bootstrap(r):
    if r.policy("bootstrap_membership_v2"):
        return
    for n, pil, body in baseline_files(r.root):
        ingest(r, pil, n["path"], n, body.read_bytes())
    r.set_policy("bootstrap_membership_v2", 1)


def observe(r, pil):
    prior = r.conn.execute("SELECT 1 FROM polls WHERE pil=? LIMIT 1", (pil,)).fetchone()
    path = "/json/nwstext_search.py?" + urlencode(
        dict(
            awipsid=pil,
            sts=STA if prior else "2026-11-01T00:00Z",
            ets=END if time.time() < END_SECONDS else FINAL,
        )
    )
    n, body = r.read(path)
    if n["status"] != 200:
        raise Paused("http_" + str(n["status"]))
    ingest(r, pil, path, n, body)


def verify(root=ROOT):
    r = Reader(root)
    schema(r)
    r.conn.execute("BEGIN")
    polls = verified = positive = brackets = 0
    for key, raw in r.conn.execute("SELECT sha,items FROM membership"):
        if sha256(raw.encode()).hexdigest() != key:
            raise ValueError("membership checksum differs")
    for poll, expected, items in r.conn.execute(
        "SELECT p.id,p.count,m.items FROM polls p LEFT JOIN poll_members pm ON pm.poll=p.id LEFT JOIN membership m ON pm.members_sha=m.sha"
    ):
        polls += 1
        if items is not None:
            if len(json.loads(items)) != expected:
                raise ValueError("membership cardinality differs")
            verified += 1
    for pid, key, pil, poll, lower in r.conn.execute(
        "SELECT product_id,sha,pil,poll,lower_sent FROM products"
    ):
        if (
            sha256((r.root / "products" / (key + ".txt")).read_bytes()).hexdigest()
            != key
        ):
            raise ValueError("product checksum differs")
        rows = r.conn.execute(
            "SELECT m.items FROM poll_members pm JOIN membership m ON m.sha=pm.members_sha WHERE pm.poll=?",
            (poll,),
        ).fetchone()
        if not rows or [pid, key] not in json.loads(rows[0]):
            raise ValueError("first appearance evidence missing")
        positive += 1
        if lower is not None:
            prev = r.conn.execute(
                """SELECT m.items FROM polls p JOIN poll_members pm ON pm.poll=p.id JOIN membership m ON m.sha=pm.members_sha WHERE p.sent=? AND p.pil=?""",
                (lower, pil),
            ).fetchone()
            if prev and [pid, key] not in json.loads(prev[0]):
                brackets += 1
            else:
                raise ValueError(
                    "previous negative snapshot missing or already contained product revision"
                )
    for f in (root / "first-responses").glob("*.json.gz"):
        if sha256(gzip.decompress(f.read_bytes())).hexdigest() != f.name.split(".")[0]:
            raise ValueError("first response differs")
    baselines = baseline_files(r.root)
    for n, pil, body in baselines:
        raw = body.read_bytes()
        saved = r.conn.execute(
            "SELECT count FROM polls WHERE pil=? AND body_sha=? AND sent=?",
            (pil, n["sha256"], n["sent"]),
        ).fetchone()
        if (
            not saved
            or saved[0] != len(json.loads(raw)["results"])
            or sha256(raw).hexdigest() != n["sha256"]
        ):
            raise ValueError("original baseline response differs")
    r.conn.close()
    return dict(
        verified_baseline_responses=len(baselines),
        polls=polls,
        polls_with_membership=verified,
        verified_first_texts=positive,
        verified_previous_absences=brackets,
    )


def evidence(through, root=ROOT):
    """Reproduce a portable receipt from the observed public records at one UTC cutoff."""
    r = Reader(root)
    schema(r)
    r.conn.execute("BEGIN")
    cutoff = instant(through)
    products = [
        x for x in product_rows(r) if instant(x["first_text_seen_utc"]) <= cutoff
    ]
    november = [x for x in products if x["station_checked"] and x["november"]]
    pairs = sorted((x["product_id"], x["text_sha256"]) for x in products)
    digest = sha256(
        "".join(f"{pid}\t{key}\n" for pid, key in pairs).encode()
    ).hexdigest()
    calls, member_polls = r.conn.execute(
        """SELECT count(*),count(pm.members_sha) FROM polls p LEFT JOIN poll_members pm
        ON pm.poll=p.id WHERE p.received<=?""",
        (cutoff,),
    ).fetchone()
    last = {}
    for row in sorted(products, key=lambda x: (x["issued_utc"], x["first_seen_utc"])):
        last[row["pil"]] = {
            k: row[k]
            for k in (
                "product_id",
                "text_sha256",
                "station",
                "period",
                "precip_inches",
                "issued_utc",
                "decision_protocol_utc",
                "first_id_seen_utc",
                "first_text_seen_utc",
                "last_negative_snapshot_utc",
                "official_finalization_confirmed",
            )
        }
    r.conn.close()
    return dict(
        as_of_utc=utc(cutoff),
        source="Iowa Environmental Mesonet /json/nwstext_search.py",
        contract_sha256=GAMMA_RESPONSE_SHA,
        gamma_request_key_sha256=GAMMA_REQUEST_SHA,
        observed_versions=len(products),
        id_and_text_pairs_sha256=digest,
        november_by_pil={p: sum(x["pil"] == p for x in november) for p in PILS},
        polls=calls,
        polls_with_membership=member_polls,
        latest_by_pil=last,
    )


def initial(root):
    return dict(
        pid=os.getpid(),
        products=0,
        november_products=0,
        latest_product=None,
        stations=list(STATIONS),
        calls_total=0,
        coverage={
            "NYC": "Central Park NY; finalized monthly table unverified",
            "Seattle": "Seattle WA WFO unverified against Seattle City Area; SeaTac separate",
            "London": "no IEM mapping; Heathrow monthly provisional rain mm is required; source not polled",
        },
        rules_sha256=GAMMA_RESPONSE_SHA,
        gamma_request_key_sha256=GAMMA_REQUEST_SHA,
    )


def status(r, state, **kw):
    d = initial(r.root)
    docs = list(product_rows(r))
    good = [x for x in docs if x["november"] and x["station_checked"]]
    latest = (
        max(good, key=lambda x: (x["issued_utc"], x["first_seen_utc"]))
        if good
        else None
    )
    calls = r.conn.execute("SELECT count(*) FROM requests").fetchone()[0]
    last = r.conn.execute("SELECT MAX(received) FROM polls").fetchone()[0]
    d.update(
        state=state,
        updated_utc=utc(time.time()),
        products=len(docs),
        november_products=len(good),
        latest_product=latest,
        last_observed=max((x["first_seen_utc"] for x in docs), default=None),
        calls_total=calls,
        last_poll_utc=utc(last) if last else None,
        november_by_pil=dict(Counter(x["pil"] for x in good)),
        missing_monthly=sorted(
            {p for p in PILS if p.startswith("CLM")} - monthly_products(r)
        ),
        **kw,
    )
    write_json(r.root / "status.json", d)
    return d


def run(root=ROOT):
    root.mkdir(exist_ok=True, parents=True)
    with (root / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        r = Reader(root)
        schema(r)
        while True:
            if (root / "STOP").exists():
                status(r, "local_stop")
                return
            now = time.time()
            plan = watch_plan(now, monthly_products(r))
            if not plan:
                missing = {p for p in PILS if p.startswith("CLM")} - monthly_products(r)
                status(
                    r,
                    "window_complete_missing_monthly" if missing else "window_complete",
                )
                return
            try:
                if exclusion_until(now, safety=25):
                    raise Paused("protected_macro_window")
                verify_policy(r)
                bootstrap(r)
                reparse(r)
                import_discovery(r)
                polled = dict(
                    r.conn.execute("SELECT pil,MAX(received) FROM polls GROUP BY pil")
                )
                retry = dict(r.conn.execute("SELECT pil,until FROM pilot_retry"))
                candidates = {
                    p: max(polled.get(p, 0) + interval, retry.get(p, 0))
                    for p, interval in plan.items()
                }
                pil = min(candidates, key=lambda p: (candidates[p], p))
                due = candidates[pil]
                if time.time() < due:
                    status(r, "observing", next_poll_utc=utc(due))
                    time.sleep(min(55, max(0.2, due - time.time())))
                    continue
                status(r, "polling", current_pil=pil, next_poll_utc=utc(due))
                try:
                    observe(r, pil)
                except (Paused, OSError) as e:
                    if isinstance(e, OSError) or str(e).startswith("http_"):
                        with r.conn:
                            r.conn.execute(
                                "INSERT OR REPLACE INTO pilot_retry VALUES(?,?)",
                                (pil, time.time() + 300),
                            )
                    raise
            except Refused as e:
                status(r, "refused", reason=str(e))
                return
            except (Paused, OSError) as e:
                due = max(
                    time.time() + 90,
                    float(r.policy("not_before") or 0),
                    exclusion_until(time.time(), safety=25),
                )
                status(r, "paused", reason=str(e)[:150], next_poll_utc=utc(due))
                time.sleep(min(90, max(1, due - time.time())))
            except (ValueError, KeyError, TypeError, sqlite3.DatabaseError) as e:
                status(r, "needs_review", reason=str(e)[:160])
                return


def arm(root=ROOT):
    root.mkdir(exist_ok=True, parents=True)
    box = Path(__file__).resolve().parents[2]
    path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    path.parent.mkdir(exist_ok=True)
    desc = dict(
        Label=LABEL,
        ProgramArguments=[
            str(box / "latency/.venv/bin/python"),
            "-m",
            "latency.dated_records.iem",
            "run",
        ],
        WorkingDirectory=str(box),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        Nice=15,
        ThrottleInterval=90,
        StandardOutPath=str(root / "worker.out"),
        StandardErrorPath=str(root / "worker.err"),
        Umask=0o077,
        LowPriorityIO=True,
    )
    if path.exists() and plistlib.loads(path.read_bytes()).get(
        "WorkingDirectory"
    ) != str(box):
        raise ValueError("unrelated launch agent")
    tmp = path.with_suffix(".new")
    tmp.write_bytes(plistlib.dumps(desc))
    tmp.replace(path)
    domain = "gui/" + str(os.getuid())
    target = domain + "/" + LABEL
    if subprocess.run(["launchctl", "print", target], capture_output=True).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)
    else:
        subprocess.run(["launchctl", "kickstart", target], check=True)
    print(LABEL)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "command", choices=["arm", "run", "status", "products", "verify", "evidence"]
    )
    cli.add_argument("--through", help="UTC cutoff for the evidence command")
    args = cli.parse_args()
    cmd = args.command
    if cmd == "arm":
        arm()
    elif cmd == "run":
        run()
    elif cmd == "evidence":
        if not args.through:
            cli.error("evidence requires --through")
        print(json.dumps(evidence(args.through), sort_keys=True, indent=2))
    elif cmd == "verify":
        print(json.dumps(verify(), sort_keys=True))
    elif cmd == "products":
        r = Reader()
        schema(r)
        for row in product_rows(r):
            print(json.dumps(row, sort_keys=True))
    else:
        print((ROOT / "status.json").read_text())
