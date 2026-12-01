"""Rebuild the 02:21 Seattle WFO publication and NO quotes from sealed local inputs."""

import gzip
import json
import sqlite3
import zlib
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace

from latency.run import DATA
from .annual_signals import universe
from .iem import parse_row, product_rows
from .precipitation_window import LIMIT, REGISTRY, c12_minute, millis
from .recorder import Depth, entries, replay


PRODUCT = "202612010221-KSEW-CDUS46-CLISEW"
SOURCE_CUTOFF = "2026-12-01T02:39:00Z"
MARKET = "6422693"
ROOT = DATA / "dated-records"


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def selected(row, *keys):
    return {key: row[key] for key in keys}


def publications(legs, product=PRODUCT):
    home = ROOT / "iem"
    with closing(readonly(home / "evidence.sqlite")) as db:
        with db:
            db.execute("BEGIN")
            rows = list(product_rows(SimpleNamespace(conn=db)))
            target = next(r for r in rows if r["product_id"] == product)
            floor, seen = db.execute(
                "SELECT lower_sent,seen FROM products WHERE product_id=? AND sha=?",
                (product, target["text_sha256"]),
            ).fetchone()
            polls = []
            for sent, received, body, members, members_sha, count in db.execute(
                """SELECT p.sent,p.received,p.body_sha,m.items,m.sha,p.count FROM polls p
                   JOIN poll_members pm ON pm.poll=p.id JOIN membership m ON m.sha=pm.members_sha
                   WHERE p.pil=? AND p.sent>=? AND p.received<=? ORDER BY p.sent""",
                (target["pil"], floor, seen),
            ):
                ids = dict(json.loads(members))
                if (
                    sha256(members.encode()).hexdigest() != members_sha
                    or len(ids) != count
                ):
                    raise ValueError("poll membership differs from its receipt")
                polls.append(
                    dict(
                        sent_ns=round(sent * 1e6) * 1000,
                        received_ns=round(received * 1e6) * 1000,
                        body_sha256=body,
                        membership_sha256=members_sha,
                        count=len(ids),
                        target_sha256=ids.get(product),
                    )
                )
    if (
        len(polls) != 2
        or polls[0]["target_sha256"] is not None
        or polls[1]["target_sha256"] != target["text_sha256"]
    ):
        raise ValueError("unverified negative/positive bracket")
    positive = gzip.decompress(
        (home / "first-responses" / (polls[1]["body_sha256"] + ".json.gz")).read_bytes()
    )
    if sha256(positive).hexdigest() != polls[1]["body_sha256"]:
        raise ValueError("positive response checksum mismatch")

    observed = {
        parse_row(target["pil"], r)["product_id"]: sha256(
            r["data"].encode()
        ).hexdigest()
        for r in json.loads(positive)["results"]
    }
    if observed != ids:
        raise ValueError("raw response differs from its membership receipt")

    stations = {}
    for pil in ("CLISEW", "CLISEA"):
        series = sorted(
            (
                r
                for r in rows
                if r["pil"] == pil
                and r["november"]
                and r["station_checked"]
                and r["issued_utc"] <= target["issued_utc"]
                and r["first_text_seen_utc"] <= target["first_text_seen_utc"]
            ),
            key=lambda r: (r["issued_utc"], r["product_id"], r["text_sha256"]),
        )
        history = []
        for r in series:
            body = (home / "products" / (r["text_sha256"] + ".txt")).read_bytes()
            if sha256(body).hexdigest() != r["text_sha256"]:
                raise ValueError("bulletin checksum mismatch")
            section = body.decode().split("PRECIPITATION (IN)", 1)[1]
            month = section.split("MONTH TO DATE", 1)[1].split()[0]
            if r["value_status"] != "numeric" or Decimal(month) != Decimal(
                r["precip_inches"]
            ):
                raise ValueError("numeric month-to-date disagrees with bulletin")
            history.append(
                selected(r, "product_id", "issued_utc", "precip_inches", "text_sha256")
            )
        hits = {}
        for leg in legs:
            if leg["upper_exclusive"] is None:
                continue
            minimum = Decimal(leg["upper_exclusive"]) + Decimal("0.05")
            hits[leg["market_id"]] = next(
                (p for p in history if Decimal(p["precip_inches"]) >= minimum), None
            )
        stations[pil] = dict(
            count=len(history),
            corrections=sum(r["correction"] for r in series),
            latest_two=history[-2:],
            first_by_issue=hits,
        )
    return dict(target=target, polls=polls, history=stations), polls[-1]["received_ns"]


def evidence_at(home, token, mark):
    book = replay(home, token, mark)
    if book["state"] != "observed" or not book["mirror"]:
        raise ValueError("expected a validated canonical YES book for this diagnostic")
    direct = book["direct_mirror_top"]
    allowed = [level for level in book["asks"] if Decimal(level[0]) <= LIMIT]
    return dict(
        canonical_received_ns=book["book_updated_ns"],
        canonical_venue_ms=book["venue_book_ms"],
        mirrored_best_no_ask=next(iter(book["asks"]), None),
        mirrored_eligible_levels=allowed,
        mirrored_eligible_shares=str(sum((Decimal(q) for _, q in allowed), Decimal(0))),
        mirrored_eligible_cost_usd=str(
            sum((Decimal(p) * Decimal(q) for p, q in allowed), Decimal(0))
        ),
        latest_direct_no_top=selected(
            direct,
            "received_ns",
            "venue_ms",
            "bid",
            "ask",
            "matches_derived_top_and_sizes",
            "same_venue_time",
        ),
        latest_direct_no_bbo_without_size=book["direct_mirror_bbo_without_size"],
    )


def prints_and_tops(home, token, start, end):
    segments, events, eligible_changes = [], [], []
    gaps = []
    prior_confirmed = prior_reason = None
    prior_levels = object()

    def mark_gap(confirmed, reason, next_header):
        gaps.append(
            dict(
                last_confirmed_ns=confirmed,
                next_header_ns=next_header,
                first_new_receipt_ns=None,
                first_valid_depth_ns=None,
                reason=reason,
            )
        )
        eligible_changes.append(
            dict(
                as_of_recv_ns=max(start, confirmed + 1),
                canonical_last_update_ns=None,
                eligible_mirrored_no_asks=None,
            )
        )

    files = sorted((home / "segments").glob("*.jsonl.zst"))
    for i, f in enumerate(files):
        opening = int(f.name.split(".")[0])
        if (
            opening >= end
            or i + 1 < len(files)
            and int(files[i + 1].name.split(".")[0]) <= start
        ):
            continue
        footer = None
        for kind, when, _, payload in entries(f):
            if kind == "header":
                u = universe(home, payload)
                session = payload["session"]
                index = u.tokens[token]["i"]
                market = u.markets[u.market_index[index]]
                yes = u.tokens[market["tokens"][market["canonical"]]]["i"]
                if token != market["tokens"][1 - market["canonical"]]:
                    raise ValueError("expected the distinct NO token")
                if segments and (
                    session != segments[-1]["session"]
                    or opening > segments[-1]["end_ns"]
                ):
                    if prior_confirmed >= opening:
                        raise ValueError("overlapping receive clocks at gap")
                    mark_gap(prior_confirmed, prior_reason, opening)
                    prior_levels = None
                depth = Depth()
                pending = (
                    gaps[-1]
                    if gaps and gaps[-1]["first_valid_depth_ns"] is None
                    else None
                )
                base = next((q for q in payload["checkpoints"] if q[0] == yes), None)
                if base is not None and pending is None:
                    _, venue, last, top, bids, asks = base
                    depth = Depth([dict(bids), dict(asks)], venue, last, top)
            if kind == "end":
                footer = when
                prior_confirmed = payload.get("confirmed_ns") or opening
                prior_reason = payload.get("reason")
            if kind == "frame":
                for update in payload:
                    if update[1] == yes:
                        depth.apply(update, when)
            if kind in ("frame", "heartbeat") and when < end:
                book = depth.levels(True)
                if pending is not None:
                    if pending["first_new_receipt_ns"] is None:
                        pending["first_new_receipt_ns"] = when
                    if book is not None:
                        pending["first_valid_depth_ns"] = when
                        pending = None
                if when < start:
                    continue
                levels = (
                    None
                    if book is None
                    else [q for q in book["asks"] if Decimal(q[0]) <= LIMIT]
                )
                if prior_levels != levels:
                    eligible_changes.append(
                        dict(
                            as_of_recv_ns=when,
                            canonical_last_update_ns=depth.last_ns,
                            eligible_mirrored_no_asks=levels,
                        )
                    )
                    prior_levels = levels
            if kind == "frame" and start <= when < end:
                for tag, asset, venue, *args in payload:
                    if asset != index or tag not in ("t", "m", "b"):
                        continue
                    # Strip extra trade fields; only market-observation data are needed.
                    events.append(
                        dict(
                            type=tag,
                            recv_ns=when,
                            venue_ms=venue,
                            values=args[:3] if tag == "t" else args,
                        )
                    )
        if footer is None:
            raise ValueError("unsealed segment")
        segments.append(
            dict(
                file=f.name,
                session=session,
                sha256=sha256(f.read_bytes()).hexdigest(),
                first_ns=opening,
                end_ns=footer,
            )
        )
    if not segments or segments[0]["first_ns"] > start:
        raise ValueError("requested WS interval not covered")
    if segments[-1]["end_ns"] < end:
        # A later sealed segment bounds a known interruption; never extend an open tail.
        if prior_reason == "rotate" or int(files[-1].name.split(".")[0]) < end:
            raise ValueError("requested WS interval not covered")
    if prior_reason != "rotate" and prior_confirmed + 1 < end:
        mark_gap(prior_confirmed, prior_reason, None)
    return dict(
        segments=segments,
        direct_no_events=events,
        mirrored_eligible_changes=eligible_changes,
        **({"depth_gaps": gaps} if gaps else {}),
    )


def direct_rest(legs, marks, cutoff=SOURCE_CUTOFF):
    # Fix the observed interval so later publications cannot change this comparison.
    assets = {leg["no_token"]: leg["condition_id"] for leg in legs}
    samples = {k: [] for k in assets}
    hashes = {}
    for minute in range(
        millis("2026-12-01T02:18:00Z") // 60000, millis(cutoff) // 60000
    ):
        row = c12_minute(
            DATA / "rewards/minutes" / f"{minute}.jsonl.zst", minute, assets
        )
        if row["routing_or_depth_faults"]:
            raise ValueError("C12 routing or depth fault")
        hashes[minute] = row["sha256"]
        for b in row["books"]:
            samples[b["token"]].append(
                selected(
                    b,
                    "sent_ms",
                    "received_ms",
                    "venue_ms",
                    "best_ask",
                    "best_ask_shares",
                    "levels_at_or_below_limit",
                    "cost_usd_at_or_below_limit",
                )
            )
    result = {}
    for m in legs:
        quotes = samples[m["no_token"]]
        result[m["market_id"]] = dict(
            count=len(quotes),
            at={
                label: {
                    "before_or_at": next(
                        (
                            q
                            for q in reversed(quotes)
                            if q["received_ms"] * 10**6 <= mark
                        ),
                        None,
                    ),
                    "after": next(
                        (q for q in quotes if q["received_ms"] * 10**6 > mark), None
                    ),
                }
                for label, mark in marks.items()
            },
        )
    return dict(minutes_sha256=hashes, no_books=result)


def generate(
    product=PRODUCT, market=MARKET, cutoff=SOURCE_CUTOFF, ws_end="2026-12-01T02:35:00Z"
):
    event = next(
        e for e in json.loads(REGISTRY.read_bytes())["events"] if e["city"] == "Seattle"
    )
    legs = event["markets"]
    publication, receive = publications(legs, product)
    source = publication["target"]
    marks = dict(
        issuance=millis(source["issued_utc"]) * 10**6,
        first_text=receive,
        protocol=millis(source["decision_protocol_utc"]) * 10**6,
    )
    if source["pil"] == "CLISEA":
        marks["first_text_plus_5s"] = receive + 5 * 10**9
        marks["first_causal_grid"] = (
            (max(receive, marks["protocol"]) - marks["protocol"] + 60 * 10**9 - 1)
            // (60 * 10**9)
        ) * 60 * 10**9 + marks["protocol"]
    dead = [
        m
        for m in legs
        if publication["history"][source["pil"]]["first_by_issue"].get(m["market_id"])
    ]
    evidence = {}
    for m in dead:
        evidence[m["market_id"]] = dict(
            **selected(m, "group_item_title", "condition_id", "no_token"),
            marks={
                k: evidence_at(ROOT / "recorder", m["no_token"], v)
                for k, v in marks.items()
            },
        )
    no_token = evidence[market]["no_token"]
    stop = millis(ws_end) * 10**6
    tape = prints_and_tops(ROOT / "recorder", no_token, marks["issuance"], stop)
    with closing(readonly(ROOT / "settlement-history.sqlite")) as conn:
        when, response, state, body = conn.execute(
            """SELECT received_ms,response_sha256,state_sha256,content_zlib FROM observations
               JOIN states ON states.sha256=state_sha256 WHERE event_id=? AND received_ms<?
               ORDER BY received_ms DESC LIMIT 1""",
            (event["event_id"], millis(cutoff)),
        ).fetchone()
    raw = zlib.decompress(body)
    if sha256(raw).hexdigest() != state:
        raise ValueError("settlement state checksum mismatch")
    g = json.loads(raw)
    return dict(
        product=publication,
        market_settlement=dict(
            cutoff_utc=cutoff,
            received_ms=when,
            response_sha256=response,
            state_sha256=state,
            event_closed=g["closed"],
            closed_markets={m["id"]: m.get("closed") for m in g["markets"]},
        ),
        marks_ns=marks,
        ws=evidence,
        **{
            "newly_crossed_wfo_no_tape"
            if source["pil"] == "CLISEW"
            else "newly_crossed_seatac_no_tape": tape
        },
        live_no_rest=direct_rest(dead, marks, cutoff),
        eligible_limit=str(LIMIT),
    )


if __name__ == "__main__":
    print(json.dumps(generate(), ensure_ascii=False, indent=2))
