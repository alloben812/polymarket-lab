"""Resolve the November London precipitation ladder from recorded Gamma receipts."""

from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path

from .annual_coverage import CATALOG, digest, stamp
from .annual_signals import universe
from .precipitation_registry import CITIES, DATA, bin_result, notes_at
from .protected_gap_1510 import summarize
from .settlement_history import state, versions
from .spotify_gap_0832 import HOME, audit_session, entries

EID = "1283557"
PAGES = Path(__file__).with_name("london-gamma-pages-1849.json.gz")
OLD = "01796151000024540000"
NEW = "01796151059568750000"


def source_checks(pages, cutoff):
    checks = {}
    for listing, key in ((True, "closed"), (False, "detail")):
        page = pages[key]
        (event,) = [e for e in page["events"] if str(e["id"]) == EID]
        measured = sha256(state(event, keep_order_acceptance=True)).hexdigest()
        receipts = [
            r
            for r in versions(HOME.parent, EID, listing=listing, changes_only=False)
            if r["received_ms"] * 10**6 <= cutoff
        ]
        first = next(
            r
            for r in receipts
            if any(bin_result(m) is not None for m in r["event"]["markets"])
        )
        if (page["received_ms"], page["response_sha256"], measured) != (
            first["received_ms"],
            first["response_sha256"],
            first["state_sha256"],
        ):
            raise ValueError("first observed payout or stored response differs")
        prior = max(
            (r for r in receipts if r["received_ms"] < first["received_ms"]),
            key=lambda r: r["received_ms"],
        )
        if prior["event"]["closed"] or any(
            bin_result(m) for m in prior["event"]["markets"]
        ):
            raise ValueError("previous receipt was already settled")
        checks[key] = dict(
            request=page["request"],
            previously_open_utc=stamp(prior["received_ms"] * 10**6),
            prior_response_sha256=prior["response_sha256"],
            first_terminal_utc=stamp(page["received_ms"] * 10**6),
            response_sha256=page["response_sha256"],
            normalized_event_sha256=measured,
        )
    listing = pages["open"]
    if (
        listing["next_cursor"] is not None
        or len(listing["events"]) >= 50
        or any(str(e["id"]) == EID for e in listing["events"])
        or checks["detail"]["normalized_event_sha256"]
        != checks["closed"]["normalized_event_sha256"]
    ):
        raise ValueError("open page incomplete or conflicting payouts")
    checks["absent_from_complete_open_page"] = dict(
        received_utc=stamp(listing["received_ms"] * 10**6),
        events=len(listing["events"]),
        response_sha256=listing["response_sha256"],
    )
    return checks


def receipt():
    pages = json.loads(gzip.decompress(PAGES.read_bytes()))
    roster = json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
    london = {m["condition_id"]: m for m in roster if m["family"] == "precip_london"}
    spotify = {m["condition_id"]: m for m in roster if m["family"] == "spotify_wrapped"}
    before, after = [HOME / "segments" / (n + ".jsonl.zst") for n in (OLD, NEW)]
    ts = next(v for k, _, _, v in entries(before) if k == "end")
    books = audit_session([NEW], spotify)
    subscription = []
    for p in (before, after):
        _, _, _, header = next(entries(p))
        subscription.append(
            len(
                london.keys()
                & {m["condition_id"] for m in universe(HOME, header).markets}
            )
        )
    logs = [json.loads(row) for row in (HOME / "gaps.jsonl").read_bytes().splitlines()]
    a, b = [r for r in logs if r["since_ns"] == ts["confirmed_ns"]]
    if (
        subscription != [7, 0]
        or a["kind"] != "gap_start"
        or not a["planned"]
        or b["kind"] != "gap_end"
        or b["end_ns"] != books.first_wire
        or b["reason"] != ts["reason"]
        or ts["reason"] != "catalog_changed"
    ):
        raise ValueError("subscription transition or recording gap differs")
    checks = source_checks(pages, books.confirmed)
    (event,) = pages["detail"]["events"]
    rows = {m["conditionId"]: m for m in event["markets"]}
    if not event["closed"] or len(london) != 7 or rows.keys() != london.keys():
        raise ValueError("London ladder is incomplete")
    payouts = []
    for cid, r in sorted(rows.items(), key=lambda item: int(item[1]["id"])):
        m = london[cid]
        winner = bin_result(r)
        if (
            r["closed"] is not True
            or r["acceptingOrders"] is not False
            or r["umaResolutionStatus"] != "resolved"
            or r["description"] != m["rules"]
            or str(r["id"]) != m["market_id"]
            or r["groupItemTitle"] != m["group_item_title"]
            or json.loads(r["clobTokenIds"]) != m["tokens"]
            or json.loads(r["outcomes"]) != m["outcomes"]
        ):
            raise ValueError("registered tokens, rules or terminal flags differ")
        payouts.append(
            dict(
                market_id=r["id"],
                cid=cid,
                bracket=r["groupItemTitle"],
                winner=winner,
                yes_no_prices=json.loads(r["outcomePrices"]),
                closed_utc=datetime.fromisoformat(r["closedTime"]).isoformat(),
            )
        )
    if sorted(p["winner"] for p in payouts) != ["No"] * 6 + ["Yes"]:
        raise ValueError("ambiguous or missing payouts")
    notes = [n for n in notes_at(DATA, stamp(books.confirmed)) if n["event_id"] == EID]
    if notes:
        raise ValueError("numeric source evidence at cutoff requires reconciliation")
    _, station, unit, precision, url, stage = CITIES[EID]
    return dict(
        cutoff_utc=stamp(books.confirmed),
        event_id=EID,
        event_close_utc=event["closedTime"],
        gamma=checks,
        contracts=payouts,
        station=station,
        unit=unit,
        precision=precision,
        required_source=url,
        required_stage=stage,
        observed_source_exhibits=len(notes),
        exact_monthly_total=None,
        eligible_model_entries=0,
        reason="Frozen RND2-04 has no automated London label; no timely Heathrow source exhibit.",
        rotation=dict(
            subscribed_london_before_after=subscription,
            last_old_receipt=stamp(ts["confirmed_ns"]),
            first_new_receipt=stamp(books.first_wire),
            gap_ns=books.first_wire - ts["confirmed_ns"],
            spotify=summarize(books, spotify),
        ),
        inputs_sha256={p.name: digest(p) for p in (PAGES, CATALOG, before, after)},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2))
