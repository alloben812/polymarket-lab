"""Replay November Seattle CLM receipts and direct YES books on fixed receive-clock ticks."""

from bisect import bisect_right
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re

import zstandard

from latency.rewards import trades
from .annual_signals import universe
from .precipitation_registry import bin_result
from .precipitation_window import LIMIT, millis
from .recorder import Depth, entries
from .seatac_cli_window import FEE_RATE, NS, budget
from .seatac_sell_0907 import settlement
from .seattle_cli_window import REGISTRY, ROOT, publications, readonly, selected

END = 1796125500 * NS  # Exclusive 11:45 UTC, 2026-12-01.
MINUTE = 60 * NS
FORMAL = END - 4 * MINUTE
PRIOR = Path(__file__).with_name("seatac-offer-0936-20261201.json")


def source(station, markets):
    pil = "CLM" + station
    pid = "202612011131-KSEW-CXUS56-" + pil
    history, seen = publications([], pid)
    row = history["target"]
    with closing(readonly(ROOT / "iem/evidence.sqlite")) as db:
        november = [
            (p, h)
            for p, h, info in db.execute(
                "SELECT product_id,sha,info FROM products WHERE pil=? AND seen<? ORDER BY product_id,sha",
                (pil, END / NS),
            )
            if json.loads(info)["november"]
        ]
    digest = row["text_sha256"]
    raw = (ROOT / "iem/products" / (digest + ".txt")).read_bytes()
    if sha256(raw).hexdigest() != digest or november != [(pid, digest)]:
        raise ValueError("unexpected first November CLM or text hash")
    section = raw.decode().split("PRECIPITATION (INCHES)", 1)[1]
    value = Decimal(re.search(r"^\s*TOTALS\s+(\d+\.\d+)\s+", section, re.M)[1])
    if (
        value != Decimal(row["precip_inches"])
        or not row["station_checked"]
        or millis(row["decision_protocol_utc"]) * 10**6 != FORMAL
    ):
        raise ValueError("monthly total, station or decision timestamp differs")
    (leg,) = [
        m
        for m in markets
        if (m["lower_inclusive"] is None or Decimal(m["lower_inclusive"]) <= value)
        and (m["upper_exclusive"] is None or value < Decimal(m["upper_exclusive"]))
    ]
    return dict(
        document=selected(
            row,
            "product_id",
            "station",
            "period",
            "issued_utc",
            "text_sha256",
            "precip_inches",
            "correction",
            "official_finalization_confirmed",
        ),
        previous_negative_first_positive=history["polls"],
        first_received_ns=seen,
        bracket=leg["group_item_title"],
        condition_id=leg["condition_id"],
        yes_token=leg["yes_token"],
        no_token=leg["no_token"],
    )


def replay_direct(stations, start):
    home = ROOT / "recorder"
    files = sorted((home / "segments").glob("*.jsonl.zst"))
    changes = {s: [] for s in stations}
    segments, prints = {}, []
    last = session = None
    for idx, path in enumerate(files):
        if int(path.name.split(".")[0]) >= END or (
            idx + 1 < len(files) and int(files[idx + 1].name.split(".")[0]) <= start
        ):
            continue
        for tag, wall, _, msg in entries(path):
            if tag == "header":
                if (last is None and wall > start) or (
                    last is not None and (last != wall or session != msg["session"])
                ):
                    raise ValueError("gap or session change in quoted interval")
                session = msg["session"]
                u = universe(home, msg)
                subscribed, depths, yes = {}, {}, {}
                for station, rec in stations.items():
                    i = u.tokens[rec["yes_token"]]["i"]
                    m = u.markets[u.market_index[i]]
                    if m["tokens"][m["canonical"]] != rec["yes_token"]:
                        raise ValueError("requested YES lacks canonical direct depth")
                    for side in ("yes", "no"):
                        meta = u.tokens[rec[side + "_token"]]
                        if meta["condition_id"] != rec["condition_id"]:
                            raise ValueError("wrong token pair")
                        subscribed[meta["i"]] = station, side
                    yes[i] = station
                    _, venue, prev, top, bids, asks = next(
                        c for c in msg["checkpoints"] if c[0] == i
                    )
                    depths[i] = Depth([dict(bids), dict(asks)], venue, prev, top)
                touched = yes
            elif tag == "frame":
                touched = set()
                for update in msg:
                    typ, i, venue, *fields = update
                    if typ == "t" and i in subscribed and start <= wall < END:
                        station, side = subscribed[i]
                        prints.append([station, side, wall, venue, *fields[:3]])
                    if i in yes and typ in ("d", "s"):
                        depths[i].apply(update, wall)
                        touched.add(i)
            elif tag == "end":
                if msg["reason"] != "rotate":
                    raise ValueError("nonrotation footer")
                last = msg["confirmed_ns"]
                continue
            else:
                continue
            for i in touched:
                depth = depths[i]
                book = depth.levels()
                asks = (
                    None
                    if book is None
                    else {Decimal(p): Decimal(s) for p, s in book["asks"]}
                )
                changes[yes[i]].append((wall, depth.last_ns, asks))
        segments[path.name] = sha256(path.read_bytes()).hexdigest()
    if last is None or last < END:
        raise ValueError("end of interval is not sealed")
    return changes, segments, prints


def costs(levels):
    shares = sum(levels.values(), Decimal(0))
    gross = sum((p * s for p, s in levels.items()), Decimal(0))
    fee = sum((FEE_RATE * p * (1 - p) * s for p, s in levels.items()), Decimal(0))
    return dict(
        level_count=len(levels),
        shares=str(shares),
        cost_before_fee_usd=str(gross),
        fee_usd=str(fee),
        cost_including_fee_usd=str(gross + fee),
        conditional_net_yes_usd=str(shares - gross - fee),
        conditional_net_no_usd=str(-gross - fee),
    )


def measure(changes, marks, first_causal):
    times = [t for t, _, _ in changes]
    if times != sorted(times):
        raise ValueError("reversed local receive clock")

    def at(t):
        i = bisect_right(times, t) - 1
        if i < 0:
            raise ValueError("no preceding book")
        return i

    def stable(t):
        window = [v for _, _, v in changes[at(t - 5 * NS) : at(t) + 1]]
        if any(v is None for v in window):
            raise ValueError("unknown depth in five-second window")
        return {
            p: min(v[p] for v in window)
            for p in sorted(window[0])
            if p <= LIMIT and all(p in v for v in window)
        }

    snapshots = {}
    for label, t in marks.items():
        _, last, book = changes[at(t)]
        if book is None:
            raise ValueError("no observed direct YES book at mark")
        p = min(book) if book else None
        snapshots[label] = dict(
            ns=t,
            canonical_depth_last_ns=last,
            best_yes_ask=None if p is None else [str(p), str(book[p])],
            best_ask_amounts=None if p is None else costs({p: book[p]}),
        )

    def grid(start):
        used = set()
        out = []
        prior = start
        for t in range(start, END, MINUTE):
            for _, _, asks in changes[at(prior) + 1 : at(t) + 1]:
                if asks is not None:
                    used.intersection_update(asks)
            levels = stable(t)
            fresh = {p: s for p, s in levels.items() if p not in used}
            used.update(fresh)
            out.append(
                dict(
                    tick_ns=t, stable=costs(levels), new_after_price_memory=costs(fresh)
                )
            )
            prior = t
        return out

    first = stable(first_causal)
    cap = budget(first)
    return dict(
        snapshots=snapshots,
        formal_grid=grid(FORMAL),
        first_causal_grid=grid(first_causal),
        first_causal_stable_direct_yes_asks=[
            [str(p), str(q)] for p, q in first.items()
        ],
        independent_fresh_50_usd_yes_example={
            k.replace("net_if_no_", "net_if_yes_"): v for k, v in cap.items()
        },
    )


def gamma_page(event):
    raw = gzip.decompress(
        Path(__file__).with_name("seattle-clm-gamma-1139.json.gz").read_bytes()
    )
    digest = sha256(raw).hexdigest()
    if digest != "f0d9e3fa1dba22ed16bde701d9f72418a871eacc58c62e8f9fa113a0911b60ce":
        raise ValueError("Gamma catalogue page changed")
    page = json.loads(raw)
    (observed,) = [e for e in page["events"] if str(e["id"]) == event["event_id"]]
    markets = {m["conditionId"]: m for m in observed["markets"]}
    if set(markets) != {m["condition_id"] for m in event["markets"]}:
        raise ValueError("different market set")
    flags = {}
    for leg in event["markets"]:
        row = markets[leg["condition_id"]]
        if (
            json.loads(row["clobTokenIds"]) != [leg["yes_token"], leg["no_token"]]
            or sha256(row["description"].encode()).hexdigest() != leg["rules_sha256"]
        ):
            raise ValueError("market tokens or rules differ")
        flags[leg["group_item_title"]] = dict(
            closed=row["closed"],
            uma=row.get("umaResolutionStatus"),
            outcome=bin_result(row),
            indicative_prices=json.loads(row["outcomePrices"]),
        )
    return dict(
        received_ms=page["received_ms"],
        response_sha256=page["response_sha256"],
        normalized_page_sha256=digest,
        event_closed=observed["closed"],
        markets=flags,
    )


def public_counts(stations, start):
    home = ROOT.parent / "rewards"
    result = []
    for minute in range(start // MINUTE, END // MINUTE):
        raw = trades.slot_path(home, minute).read_bytes()
        slot = json.loads(zstandard.ZstdDecompressor().decompress(raw))
        if not (
            slot["minute"] == minute
            and slot["complete"]
            and slot["bracket_older_s"] < minute * 60
            and slot["bracket_latest_s"] >= (minute + 1) * 60
        ):
            raise ValueError("minute of public trades is incomplete")
        routing = trades.market_tokens(home, minute)
        result.append(
            dict(
                minute=minute,
                sha256=sha256(raw).hexdigest(),
                market_counts={
                    s: slot["counts"].get(r["condition_id"], 0)
                    for s, r in stations.items()
                },
                token_details_routed={
                    s: [
                        side
                        for side in ("yes", "no")
                        if routing.get(r[side + "_token"]) == r["condition_id"]
                    ]
                    for s, r in stations.items()
                },
            )
        )
    return result


def receipt():
    event = next(
        e for e in json.loads(REGISTRY.read_bytes())["events"] if e["city"] == "Seattle"
    )
    stations = {s: source(s, event["markets"]) for s in ("SEW", "SEA")}
    wfo, sea = [r["first_received_ns"] for r in stations.values()]
    if not wfo < FORMAL < sea < END:
        raise ValueError("unexpected observation order")
    first_causal = -(-sea // MINUTE) * MINUTE
    marks = dict(
        wfo_receipt=wfo,
        formal_1141=FORMAL,
        last_grid_before_airport=first_causal - MINUTE,
        airport_receipt=sea,
        first_grid_after_airport=first_causal,
    )
    changes, segments, prints = replay_direct(stations, wfo - 5 * NS)
    prior = json.loads(PRIOR.read_bytes())
    if (
        prior["condition_id"] != stations["SEW"]["condition_id"]
        or Decimal(prior["prior_budget"]["total_usd"]) != 50
    ):
        raise ValueError("prior illustrative NO ticket differs")
    return dict(
        cutoff_exclusive_ns=END,
        frozen_label_station="SEA",
        market_station=event["station"],
        contract_source=event["source_url"],
        required_publication=event["publication_required"],
        sources=stations,
        segments_sha256=segments,
        ws_trade_start_ns=wfo - 5 * NS,
        ws_trades_station_outcome_receive_ns_venue_ms_side_price_size=prints,
        direct_yes={
            s: measure(series, marks, first_causal if s == "SEA" else FORMAL)
            for s, series in changes.items()
        },
        prior_no=dict(
            source_sha256=sha256(PRIOR.read_bytes()).hexdigest(),
            **prior["prior_budget"],
        ),
        gamma_catalog_page=gamma_page(event),
        public_trade_minutes=public_counts(stations, wfo - 5 * NS),
        gamma_direct={
            s: settlement(r["condition_id"], END // NS) for s, r in stations.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
