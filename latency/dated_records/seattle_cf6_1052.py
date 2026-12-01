"""Verify the first November day-30 CF6 for each Seattle station, as of 10:55 UTC."""

from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import zlib

from .annual_signals import universe
from .nyc_cf6_1022 import books, cf6
from .precipitation_registry import bin_result
from .recorder import entries
from .seattle_cli_window import REGISTRY, ROOT, publications, readonly

NS = 10**9
FORMAL = 1796121600 * NS
END = 1796122500 * NS
PREVIOUS = Path(__file__).with_name("seatac-offer-0936-20261201.json")
STATIONS = ("SEW", "SEA")


def source_for(station, legs, db):
    pil = "CF6" + station
    product = "202612011030-KSEW-CXUS55-" + pil
    src, seen = publications(legs, product)
    target = src["target"]
    recent = cf6(target["text_sha256"])
    if not (
        recent["day_count"] == 30
        and recent["final_footer"]
        and recent["preliminary_header"]
        and recent["total_inches"] == target["precip_inches"]
    ):
        raise ValueError("unexpected current CF6")
    previous = [
        (pid, sha)
        for pid, sha, raw in db.execute(
            "SELECT product_id,sha,info FROM products WHERE pil=? AND seen<? ORDER BY product_id,seen",
            (pil, seen / NS),
        )
        if json.loads(raw)["november"] and pid != product
    ]
    for _, digest in previous:
        data = (ROOT / "iem/products" / (digest + ".txt")).read_bytes()
        if sha256(data).hexdigest() != digest or re.search(
            rb"^30\s+-?\d+\s+-?\d+", data, re.M
        ):
            raise ValueError(
                "earlier November CF6 has a day-30 row or a different digest"
            )
    old_id, old_sha = previous[-1]
    old = cf6(old_sha)
    cli = src["history"]["CLI" + station]["latest_two"][-1]
    (first_cli,) = db.execute(
        "SELECT seen FROM products WHERE product_id=? AND sha=?",
        (cli["product_id"], cli["text_sha256"]),
    ).fetchone()
    cli = dict(cli, first_received_ns=round(first_cli * 1_000_000) * 1000)
    known = Decimal(cli["precip_inches"])
    if (
        cli["first_received_ns"] >= seen
        or old["day_count"] != 29
        or Decimal(old["total_inches"]) + Decimal(recent["day_30_inches"]) != known
        or known != Decimal(recent["total_inches"])
    ):
        raise ValueError("CF6 and prior November CLI totals differ")
    (candidate,) = [
        leg
        for leg in legs
        if (leg["lower_inclusive"] is None or Decimal(leg["lower_inclusive"]) <= known)
        and (leg["upper_exclusive"] is None or known < Decimal(leg["upper_exclusive"]))
    ]
    return dict(
        target=target,
        polling_bracket=src["polls"],
        received_ns=seen,
        cf6=recent,
        prior_november_versions_without_day_30=len(previous),
        previous_cf6=dict(product_id=old_id, **old),
        previous_cli=cli,
        conditional_bucket=candidate["group_item_title"],
        cid=candidate["condition_id"],
    )


def gamma(db, legs):
    ms, response, digest, blob = db.execute(
        """SELECT received_ms,response_sha256,state_sha256,content_zlib FROM observations o
        JOIN states s ON s.sha256=o.state_sha256 WHERE event_id=? AND received_ms<? ORDER BY received_ms DESC LIMIT 1""",
        ("1283558", END // 1_000_000),
    ).fetchone()
    raw = zlib.decompress(blob)
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Gamma state checksum mismatch")
    event = json.loads(raw)
    by_cid = {m["conditionId"]: m for m in event["markets"]}
    if set(by_cid) != {m["condition_id"] for m in legs}:
        raise ValueError("market set changed")
    flags = {}
    for m in legs:
        r = by_cid[m["condition_id"]]
        if (
            json.loads(r["clobTokenIds"]) != [m["yes_token"], m["no_token"]]
            or sha256(r["description"].encode()).hexdigest() != m["rules_sha256"]
        ):
            raise ValueError("market rules or tokens changed")
        flags[m["group_item_title"]] = dict(
            closed=r["closed"], uma=r.get("umaResolutionStatus"), outcome=bin_result(r)
        )
    return dict(
        response_received_ms=ms,
        response_sha256=response,
        state_sha256=digest,
        event_closed=event["closed"],
        legs=flags,
    )


def tape(legs, ticks):
    home = ROOT / "recorder"
    files = sorted((home / "segments").glob("*.jsonl.zst"))
    segments, prints = {}, []
    last = session = None
    depths = Counter()
    for f, nxt in zip(files, files[1:]):
        if (
            int(nxt.name.split(".")[0]) <= FORMAL - 5 * NS
            or int(f.name.split(".")[0]) >= END
        ):
            continue
        for k, ns, _, row in entries(f):
            if k == "header":
                if (last is None and ns > FORMAL - 5 * NS) or (
                    last is not None and (ns != last or row["session"] != session)
                ):
                    raise ValueError(
                        "missing coverage before or between sealed segments"
                    )
                u = universe(home, row)
                ids = {
                    u.tokens[m[side + "_token"]]["i"]: (m["condition_id"], side)
                    for m in legs
                    for side in ("yes", "no")
                }
                session = row["session"]
            if k == "frame":
                for tag, i, venue, *args in row:
                    if i not in ids:
                        continue
                    if tag == "t" and FORMAL <= ns < END:
                        prints.append(
                            dict(
                                received_ns=ns,
                                venue_ms=venue,
                                cid=ids[i][0],
                                outcome=ids[i][1],
                                side=args[0],
                                price=args[1],
                                shares=args[2],
                            )
                        )
                    if tag in ("d", "s") and ids[i][1] == "yes":
                        for t in ticks:
                            if t - 5 * NS < ns <= t:
                                depths[t] += 1
            if k == "end":
                if row["reason"] != "rotate":
                    raise ValueError("gap in the fixed interval")
                last = row["confirmed_ns"]
        segments[f.name] = sha256(f.read_bytes()).hexdigest()
    if last is None or last < END or any(depths.values()):
        raise ValueError(
            "missing endpoint or changed canonical depth in a five-second decision window"
        )
    return dict(
        start_ns=FORMAL,
        end_exclusive_ns=END,
        segments_sha256=segments,
        ws_trades=prints,
        canonical_depth_updates_in_five_seconds={t: depths[t] for t in ticks},
    )


def receipt():
    event = next(
        e for e in json.loads(REGISTRY.read_bytes())["events"] if e["city"] == "Seattle"
    )
    legs = event["markets"]
    with closing(readonly(ROOT / "iem/evidence.sqlite")) as db:
        db.execute("BEGIN")
        products = {s: source_for(s, legs, db) for s in STATIONS}
        clm = [
            pid
            for pid, info in db.execute(
                "SELECT product_id,info FROM products WHERE pil IN ('CLMSEA','CLMSEW') AND seen<? ORDER BY product_id,sha",
                (END / NS,),
            )
            if json.loads(info)["november"]
        ]
    with closing(readonly(ROOT / "settlement-history.sqlite")) as db:
        close = gamma(db, legs)
    wfo, sea = [products[s]["received_ns"] for s in STATIONS]
    if not FORMAL < wfo < sea < END:
        raise ValueError("unexpected document receipt order")
    first_grid = -(-sea // (60 * NS)) * 60 * NS
    ticks = [FORMAL, first_grid - 60 * NS, first_grid]
    marks = dict(
        formal=ticks[0],
        prior_minute=ticks[1],
        just_before_first=wfo - 1,
        wfo=wfo,
        airport=sea,
        first_causal=ticks[2],
    )
    selected_legs = [
        m for m in legs if m["condition_id"] in {p["cid"] for p in products.values()}
    ]
    book_marks = {
        k: dict(ns=t, books=books(selected_legs, t)) for k, t in marks.items()
    }
    wire = tape(selected_legs, ticks)
    prior = json.loads(PREVIOUS.read_bytes())
    budget = prior["prior_budget"]
    if (
        Decimal(budget["total_usd"]) != 50
        or prior["condition_id"] != products["SEW"]["cid"]
    ):
        raise ValueError("previous paper budget or condition differs")
    return dict(
        as_of_ns=END,
        station_in_contract=event["station"],
        contract_source=event["source_url"],
        products=products,
        monthly_clm_at_cutoff=clm,
        gamma=close,
        tokens={
            m["condition_id"]: {"yes": m["yes_token"], "no": m["no_token"]}
            for m in selected_legs
        },
        source=wire,
        book_marks=book_marks,
        previous_ticket=budget,
        previous_ticket_receipt_sha256=sha256(PREVIOUS.read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
