"""Resolve the 0012Z paper-recording universe through public Polymarket metadata."""

import argparse
import gzip
from collections import defaultdict
from http.client import HTTPException
import os
import plistlib
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from latency.disk_policy import RECORDER_STOP
from latency.forward_paper.legacy import bytes_used
from latency.run import load_json, write_json
from latency.tape_sweep.fetch import exclusion_until
from pmlab.gamma import jfield
from .catalog_net import Deferred, Gamma, ROOT

TAGS = ("best-of-2026", "google-search", "spotify", "time-poty", "precipitation")
QUERIES = (
    "precipitation in November",
    "Year in Search",
    "searched on Google",
    "Spotify Wrapped",
    "Spotify 2026",
    "Person of the Year",
)
FAMILIES = (
    "precip_nyc",
    "precip_seattle",
    "precip_london",
    "year_in_search",
    "spotify_wrapped",
    "time_poy",
)
CITIES = {
    "nyc": "nyc",
    "new york city": "nyc",
    "new york": "nyc",
    "seattle": "seattle",
    "london": "london",
}


def family(e):
    title = (e.get("title") or "").casefold().replace("’", "'").strip(" ?")
    desc = (e.get("description") or "").casefold()
    if not desc:
        desc = " ".join(
            m.get("description") or "" for m in (e.get("markets") or [])[:2]
        ).casefold()
    if re.search(r"\b(?:19\d\d|20(?:[01]\d|2[0-5]))\b", title):
        return None
    year = re.search(r"\b2026\b", title) or re.search(
        r"\b2026\b", desc.split("\n", 1)[0]
    )
    if not year:
        return None
    city = re.fullmatch(
        r"(?:monthly )?(?:precipitation|rainfall) in (nyc|new york city|new york|seattle|london) (?:in |for )?november(?: 2026)?",
        title,
    )
    if city and "november" in desc:
        return "precip_" + CITIES[city[1]]
    if (
        ("google" in title and "search" in title)
        or "official year in search" in desc[:220]
    ) and "year in search" in desc:
        return "year_in_search"
    if (
        "spotify" in title
        or "wrapped" in title
        or (
            "spotify releases an annual report" in desc[:150]
            and re.search(r"\b(song|artist|album|podcast)s?\b", title)
        )
    ) and (
        "spotify" in desc
        and (
            "wrapped" in title
            or ("annual" in desc or "wrapped" in desc)
            and re.search(r"\b(?:top|#\d+|most[ -]streamed)\b|#\d+", title)
        )
    ):
        if not re.search(r"\b(?:month|week|day|november|october)\b", title):
            return "spotify_wrapped"
    if (
        (
            ("time" in title and ("person of the year" in title or "poty" in title))
            or (
                "time" in title
                and "shortlist" in title
                and "person of the year" in desc[:210]
            )
        )
        and "person of the year" in desc
        and "financial times" not in title
    ):
        return "time_poy"
    return None


def role(fam, title):
    t = title.lower().strip(" ?")
    if fam.startswith("precip_"):
        return "monthly_ladder"
    if t in {
        "#1 searched person on google 2026",
        "top spotify artist 2026",
        "time person of the year 2026",
    }:
        return "headline"
    return "side"


def market(e, m, fam, at):
    raw_tokens = jfield(m.get("clobTokenIds"))
    raw_outcomes = jfield(m.get("outcomes"))
    prices = jfield(m.get("outcomePrices"))
    tokens = raw_tokens if isinstance(raw_tokens, list) else []
    outcomes = raw_outcomes if isinstance(raw_outcomes, list) else []
    cid = m.get("conditionId")
    valid = bool(
        isinstance(cid, str)
        and re.fullmatch("0x[0-9a-fA-F]{64}", cid)
        and len(tokens) == len(outcomes) == 2
        and all(isinstance(x, str) and re.fullmatch("[0-9]{1,80}", x) for x in tokens)
        and all(isinstance(x, str) and x.strip() for x in outcomes)
        and len(set(tokens)) == len(set(outcomes)) == 2
    )
    indexes = [0, 1] if valid else list(range(len(outcomes)))
    if valid and [x.casefold() for x in outcomes] == ["no", "yes"]:
        indexes = [1, 0]
    if valid:
        tokens = [tokens[i] for i in indexes]
        outcomes = [outcomes[i] for i in indexes]
    if isinstance(prices, list) and len(prices) == 2:
        prices = [str(prices[i]) for i in indexes] if valid else prices
    else:
        prices = None
    closed = e.get("closed") is True or m.get("closed") is True
    active = (
        not closed
        and not e.get("archived")
        and not m.get("archived")
        and e.get("active") is not False
        and (m.get("active") is True or m.get("acceptingOrders") is True)
    )
    recorded = bool(
        valid
        and not e.get("archived")
        and not m.get("archived")
        and e.get("closed") is False
        and m.get("closed") is False
        and m.get("enableOrderBook") is not False
    )
    winner = None
    if valid and m.get("closed") is True and prices:
        try:
            payouts = [Decimal(str(p)) for p in prices]
            if all(p.is_finite() for p in payouts) and sorted(payouts) == [0, 1]:
                winner = outcomes[payouts.index(1)]
        except InvalidOperation:
            pass
    return dict(
        study="RND2-04" if fam.startswith("precip") else "RND2-02",
        family=fam,
        event_slug=e["slug"],
        event_id=str(e["id"]),
        role=role(fam, e["title"]),
        condition_id=cid,
        market_id=str(m.get("id") or ""),
        slug=m.get("slug"),
        question=m.get("question"),
        group_item_title=m.get("groupItemTitle"),
        outcomes=outcomes,
        tokens=tokens,
        active=active,
        closed=m.get("closed"),
        gamma_active=m.get("active"),
        event_closed=e.get("closed"),
        accepting_orders=m.get("acceptingOrders"),
        book_enabled=m.get("enableOrderBook"),
        archived=m.get("archived"),
        recordable=recorded,
        side_binding_valid=valid,
        end_date=m.get("endDate"),
        closed_time=m.get("closedTime"),
        accepting_since=m.get("acceptingOrdersTimestamp"),
        resolution_source=m.get("resolutionSource"),
        rules=m.get("description"),
        closed_winner=winner,
        observed_ms=at,
    )


def verify_binding(previous, current):
    if previous["side_binding_valid"] and current["side_binding_valid"]:
        before = dict(zip(previous["tokens"], previous["outcomes"]))
        after = dict(zip(current["tokens"], current["outcomes"]))
        if previous["condition_id"] != current["condition_id"] or before != after:
            raise ValueError(
                "Gamma changed condition or token/outcome mapping for market "
                + current["market_id"]
            )


def build(pages, prior, coverage):
    seen_events = {}
    by_event = defaultdict(dict)
    for p in sorted(pages, key=lambda p: p["received_ms"]):
        for e in p["events"]:
            fam = family(e)
            if not fam:
                continue
            eid = str(e["id"])
            seen_events[eid] = (e, fam, p)
            for m in e["markets"]:
                if not m.get("id"):
                    raise ValueError("missing Gamma market id in " + eid)
                row = market(e, m, fam, p["received_ms"])
                row["source_request"] = p["request"]
                existing = by_event[eid].get(row["market_id"])
                if existing:
                    verify_binding(existing, row)
                by_event[eid][row["market_id"]] = row
    ms = max((p["received_ms"] for p in pages), default=None)
    heads = []
    rows = []
    seen_ids = {}
    for eid, (e, fam, p) in sorted(seen_events.items()):
        heads.append(
            dict(
                event_id=eid,
                slug=e["slug"],
                title=e["title"],
                family=fam,
                role=role(fam, e["title"]),
                event_closed=e.get("closed"),
                end_date=e.get("endDate"),
                closed_time=e.get("closedTime"),
                tags=e["tags"],
                market_count=len(by_event[eid]),
                rules=e.get("description"),
                received_ms=p["received_ms"],
                response_sha256=p["response_sha256"],
            )
        )
        for row in by_event[eid].values():
            key = row["condition_id"] or "market:" + row["market_id"]
            if key in seen_ids:
                raise ValueError("same condition in multiple selected events: " + key)
            if e.get("closed") is True:
                row.update(event_closed=True, active=False, recordable=False)
            seen_ids[key] = row
            rows.append(row)
    prior = prior or {}
    for m in prior.get("markets", []):
        key = m["condition_id"] or "market:" + m["market_id"]
        if key in seen_ids:
            verify_binding(m, seen_ids[key])
            continue
        retained = dict(m, missing_from_latest_scan=True)
        if (
            m["event_id"] in seen_events
            and seen_events[m["event_id"]][0].get("closed") is True
        ):
            retained.update(event_closed=True, active=False, recordable=False)
        rows.append(retained)
    present = {h["event_id"] for h in heads}
    heads.extend(
        dict(h, missing_from_latest_scan=True)
        for h in prior.get("events", [])
        if h["event_id"] not in present
    )
    rows.sort(key=lambda m: (m["family"], m["event_slug"], m["market_id"]))
    seen_tokens = set()
    for m in rows:
        if not m["side_binding_valid"]:
            continue
        if seen_tokens.intersection(m["tokens"]):
            raise ValueError("same CLOB token assigned to more than one condition")
        seen_tokens.update(m["tokens"])
    counts = {}
    for fam in FAMILIES:
        subset = [m for m in rows if m["family"] == fam]
        counts[fam] = dict(
            events=sum(h["family"] == fam for h in heads),
            markets=len(subset),
            recordable=sum(m["recordable"] for m in subset),
            closed=sum(m["closed"] is True for m in subset),
            accepting=sum(
                m["accepting_orders"] is True and m["recordable"] for m in subset
            ),
            unknown_pairs=sum(not m["side_binding_valid"] for m in subset),
            retained_unseen=sum(
                bool(m.get("missing_from_latest_scan")) for m in subset
            ),
        )
    return dict(
        schema_version=1,
        observed_ms=ms,
        events=heads,
        markets=rows,
        counts=counts,
        coverage=coverage,
        market_scope_sha256=sha256(
            json.dumps(
                [(m["condition_id"], m["tokens"], m["outcomes"]) for m in rows],
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
    )


TAG_TTL = 1800
DISCOVERY_TTL = 6 * 3600
DETAIL_TTL = 2 * 3600
LABEL = "lab.polymarket.dated-records-catalog"
CODE = Path(__file__).resolve().parent
VERSION = "edc5c23fc5a8b70e23ad3acaf5bd32e556a426b8"


def tag_pages(client, tag, closed):
    params = dict(
        tag_slug=tag,
        closed=closed,
        end_date_min="2026-10-01T00:00:00Z",
        limit=50,
        order="id",
        ascending="true",
    )
    cursors = set()
    for i in range(50):
        page = client.page(
            "/events/keyset",
            params,
            ttl=TAG_TTL if closed == "false" else DISCOVERY_TTL,
        )
        yield page
        nxt = page.get("next_cursor")
        if not nxt:
            return
        if nxt in cursors or not page["events"]:
            raise Deferred("inconsistent_keyset_pagination")
        cursors.add(nxt)
        params = {**params, "after_cursor": nxt}
    raise Deferred("keyset_safety_limit")


def search_pages(client, text):
    seen = set()
    for i in range(1, 81):
        page = client.page(
            "/public-search",
            dict(q=text, limit_per_type=30, page=i, keep_closed_markets=1),
            ttl=DISCOVERY_TTL,
        )
        ids = {str(e["id"]) for e in page["events"]}
        if ids and ids <= seen:
            raise Deferred("search_page_repeated")
        seen.update(ids)
        yield page
        state = page.get("pagination")
        if not isinstance(state, dict) or not isinstance(state.get("hasMore"), bool):
            raise Deferred("search_cursor_unreported")
        if not state["hasMore"]:
            return
        if not ids:
            raise Deferred("empty_more_search_page")
    raise Deferred("search_safety_limit")


def discovery(client, prior):
    pages = []
    scans = []
    gaps = []
    for kind, name, iterator in (
        *(
            ("tag", f"{tag}:{closed}", tag_pages(client, tag, closed))
            for tag in TAGS
            for closed in ("false", "true")
        ),
        *(("search", q, search_pages(client, q)) for q in QUERIES),
    ):
        n = 0
        complete = False
        try:
            for page in iterator:
                pages.append(page)
                n += 1
            complete = True
        except Deferred as err:
            if str(err).startswith(
                ("gamma_host_", "protected_macro", "disk_guard", "catalog_storage")
            ):
                raise
            gaps.append(dict(source=name, reason=str(err)))
        scans.append(dict(kind=kind, name=name, pages=n, exhausted=complete))
    ids = {str(e["id"]) for p in pages for e in p["events"] if family(e)}
    ids.update(h["event_id"] for h in prior.get("events", ()))
    checked = set()
    for eid in sorted(ids):
        try:
            page = client.page("/events/" + eid, {}, ttl=DETAIL_TTL)
            if len(page["events"]) != 1 or str(page["events"][0].get("id")) != eid:
                raise Deferred("event_detail_identity_changed")
            if not family(page["events"][0]):
                raise Deferred("event_rules_changed_or_unrecognized")
            pages.append(page)
            checked.add(eid)
        except Deferred as err:
            if str(err).startswith(
                ("gamma_host_", "protected_macro", "disk_guard", "catalog_storage")
            ):
                raise
            gaps.append(dict(source="event:" + eid, reason=str(err)))
    if not pages:
        raise Deferred("no_observed_pages")
    proof = client.proof
    return pages, dict(
        state="partial" if gaps else "enumerated",
        scan_completed_ms=time.time_ns() // 1_000_000,
        scans=scans,
        gaps=gaps,
        event_details_checked=len(checked),
        event_details_expected=len(ids),
        source_requests=proof,
        protocol_revision=VERSION,
        scope="All pages of the named Gamma tag scans (both closed flags, event end date on or after 2026-10-01), public full-text searches including closed legs, plus direct event details. Unindexed or differently titled and untagged events outside these routes are unverified.",
    )


def refresh(root=ROOT):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    path = root / "catalog.json"
    with (root / "catalog.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        now = time.time()
        policy = load_json(root / "gamma-policy.json", {})
        if policy.get("refused"):
            raise Deferred("gamma_host_http_403")
        if policy.get("until", 0) > now:
            raise Deferred("gamma_host_http_429")
        if exclusion_until(now, safety=35):
            raise Deferred("protected_macro_window")
        if (
            bytes_used() >= RECORDER_STOP
            or shutil.disk_usage(root).free < 2_000_000_000
        ):
            raise Deferred("disk_guard")
        prior = load_json(path, {})
        client = Gamma(root)
        pages, coverage = discovery(client, prior)
        doc = build(pages, prior, coverage)
        write_json(path, doc)
        return doc


def state(doc):
    return dict(
        catalog_observed_ms=doc["observed_ms"],
        events=len(doc["events"]),
        markets=len(doc["markets"]),
        scope_sha256=doc["market_scope_sha256"],
        counts=doc["counts"],
        stage=doc["coverage"]["state"],
    )


def snapshot(root, destination):
    doc = load_json(root / "catalog.json")
    raw = json.dumps(
        doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    published_at = datetime.fromtimestamp(doc["observed_ms"] / 1000, UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    path = destination / f"catalog-{published_at}.json.gz"
    if path.exists():
        with gzip.open(path, "rt") as existing:
            published = json.load(existing)
        # Rechecking cached pages changes the check time without a new source observation.
        for record in (published, doc):
            record["coverage"].pop("scan_completed_ms", None)
        if published != doc:
            raise ValueError(
                "an immutable snapshot already exists for this observation time"
            )
    else:
        with path.open("xb") as target:
            with gzip.GzipFile(
                fileobj=target, mode="wb", mtime=0, filename="", compresslevel=9
            ) as out:
                out.write(raw)
    return state(doc)


def arm():
    config = dict(
        Label=LABEL,
        ProgramArguments=[
            sys.executable,
            "-m",
            "latency.dated_records.catalog",
            "refresh",
        ],
        WorkingDirectory=str(CODE.parents[1]),
        RunAtLoad=True,
        StartInterval=900,
        Nice=10,
        StandardOutPath=str(ROOT / "catalog.out"),
        StandardErrorPath=str(ROOT / "catalog.err"),
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / "catalog.plist"
    path.write_bytes(plistlib.dumps(config))
    domain = f"gui/{os.getuid()}"
    proc = subprocess.run(
        ["launchctl", "print", domain + "/" + LABEL],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if proc.returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("refresh", "arm", "status", "snapshot"))
    args = parser.parse_args()
    if args.action == "arm":
        arm()
        return
    if args.action == "status":
        print(json.dumps(load_json(ROOT / "catalog-status.json", {}), indent=2))
        return
    if args.action == "snapshot":
        print(json.dumps(snapshot(ROOT, CODE)))
        return
    try:
        status = state(refresh())
    except BlockingIOError:
        return
    except (Deferred, OSError, HTTPException, ValueError, KeyError) as exc:
        status = dict(stage="waiting", reason=f"{type(exc).__name__}: {str(exc)[:180]}")
    status["checked_ms"] = time.time_ns() // 1_000_000
    write_json(ROOT / "catalog-status.json", status)
    print(json.dumps(status))


if __name__ == "__main__":
    main()
