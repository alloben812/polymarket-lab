"""Measure ten minutes of side books on the receipt clock after a potential headline print."""

import argparse
from collections import Counter
from decimal import Decimal
import fcntl
import gzip
from hashlib import sha256
import json
from pathlib import Path

from .annual_signals import (
    HEADLINES,
    assemble,
    atomic,
    classify,
    holes,
    index,
    universe,
)
from .recorder import Depth, ROOT, S, entries, raw
from .spotify_continuity import publish as publish_spotify


WINDOW = 600 * S


def shape(depth):
    levels = depth.levels()
    if levels is None:
        return None
    return [bool(levels["bids"]), bool(levels["asks"])]


def same_top(depth, proof, wall):
    if depth.last_ns != wall or depth.venue_ms is None or proof[2] != depth.venue_ms:
        return None
    book = depth.levels(True)
    if book is None:
        return None
    for name, actual in zip(("bids", "asks"), proof[3:], strict=True):
        predicted = next(iter(book[name]), None)
        if predicted is None and actual is None:
            continue
        if (
            predicted is None
            or actual is None
            or list(map(Decimal, predicted)) != list(map(Decimal, actual))
        ):
            return False
    return True


def quote_at_five(depth):
    levels = depth.levels()
    if levels is None:
        return {"state": "unknown_depth", "displayed_usd": None}
    asks = levels["asks"]
    visible = sum(
        (Decimal(p) * Decimal(z) for p, z in asks if Decimal(p) <= Decimal("0.95")),
        Decimal(0),
    )
    state = (
        "empty_ask"
        if not asks
        else "all_asks_above_limit"
        if Decimal(asks[0][0]) > Decimal("0.95")
        else "positive_below_50"
        if visible < 50
        else "at_least_50"
    )
    return dict(
        state=state,
        displayed_usd=str(visible),
        best_ask=asks[0] if asks else None,
        last_book_receive_ns=depth.last_ns,
        last_book_venue_ms=depth.venue_ms,
    )


def summarize_five(rows):
    counts = Counter(r["at_five"]["state"] for r in rows)
    unknown = sum(n for k, n in counts.items() if k.startswith("unknown"))
    return dict(
        markets=len(rows),
        known=len(rows) - unknown,
        unknown=unknown,
        ask_at_or_below_095=counts["at_least_50"] + counts["positive_below_50"],
        at_least_50=counts["at_least_50"],
        known_unavailable=counts["empty_ask"] + counts["all_asks_above_limit"],
        by_state=dict(sorted(counts.items())),
    )


def study_window(home, scans, catalog, anchor):
    start = anchor["recv_ns"]
    stop = start + WINDOW
    family = anchor["family"]
    markets = {
        m["condition_id"]: m
        for m in catalog["markets"]
        if m["family"] == family and m["event_slug"] != HEADLINES[family]
    }
    stats = {cid: Counter() for cid in markets}
    spans = []
    files = []
    at_five = {}
    at = start + 5 * S
    for d in scans:
        if d["first_ns"] is None:
            continue
        lo = max(start, d["first_ns"])
        hi = min(stop, d["confirmed_ns"])
        if hi < lo or d["header_ns"] >= stop:
            continue
        spans.append((lo, hi))
        path = home / "segments" / d["file"]
        files.append(
            dict(
                file=d["file"],
                sha256=d["sha256"],
                scope=d["universe"],
                start_ns=lo,
                end_ns=hi,
            )
        )

        def accrue(i, t):
            dt = max(0, min(hi, t) - max(lo, changed[i]))
            changed[i] = t
            if dt <= 0 or states[i] is None:
                return
            s = stats[direct[i]]
            s["known_full_canonical_ns"] += dt
            bid, ask = states[i]
            s["with_bid_ns"] += dt * bid
            s["with_ask_ns"] += dt * ask
            s["two_sided_ns"] += dt * (bid and ask)

        need_five = lo <= at <= hi

        def snapshot():
            at_five.clear()
            at_five.update((cid, quote_at_five(depths[i])) for i, cid in direct.items())
            for cid in markets.keys() - at_five.keys():
                at_five[cid] = {"state": "unknown_outside_scope", "displayed_usd": None}

        for kind, wall, _, payload in entries(path):
            if kind == "header":
                u = universe(home, payload)
                direct = {}
                opposite = {}
                for m in u.markets:
                    cid = m["condition_id"]
                    if cid not in markets:
                        continue
                    check = markets[cid]
                    expected = dict(
                        zip(check["tokens"], check["outcomes"], strict=True)
                    )
                    if expected != dict(zip(m["tokens"], m["outcomes"], strict=True)):
                        raise ValueError("changed token binding")
                    idx = m["canonical"]
                    if (
                        m["outcomes"][idx].casefold() != "yes"
                        or m["outcomes"][1 - idx].casefold() != "no"
                    ):
                        raise ValueError("unbound canonical side")
                    i = u.tokens[m["tokens"][idx]]["i"]
                    direct[i] = cid
                    opposite[u.tokens[m["tokens"][1 - idx]]["i"]] = i
                    stats[cid]["subscribed_scope_ns"] += hi - lo
                depths = {i: Depth() for i in direct}
                for i, ts, when, top, bids, asks in payload["checkpoints"]:
                    if i in direct:
                        depths[i] = Depth([dict(bids), dict(asks)], ts, when, top)
                states = {i: shape(depth) for i, depth in depths.items()}
                changed = {i: lo for i in direct}
            elif kind == "frame":
                if need_five and wall > at:
                    snapshot()
                    need_five = False
                if wall > hi:
                    break
                touched = set()
                mirrors = []
                for e in payload:
                    k, i = e[:2]
                    if i in direct:
                        stats_key = direct[i]
                        if k in ("d", "s"):
                            depths[i].apply(e, wall)
                            touched.add(i)
                    elif i in opposite:
                        stats_key = direct[opposite[i]]
                        if k == "m":
                            mirrors.append((opposite[i], e))
                    else:
                        continue
                    if lo <= wall < stop and k in ("t", "m", "b", "s", "d"):
                        stats[stats_key]["messages_" + k] += 1
                for i in touched:
                    accrue(i, wall)
                    states[i] = shape(depths[i])
                if lo <= wall < stop:
                    for i, e in mirrors:
                        match = same_top(depths[i], e, wall)
                        key = (
                            "unknown"
                            if match is None
                            else ("match" if match else "mismatch")
                        )
                        stats[direct[i]]["mirror_top_" + key] += 1
        if need_five:
            snapshot()
        for i in direct:
            accrue(i, hi)
    rows = []
    for cid, m in sorted(markets.items()):
        c = stats[cid]
        known = c["known_full_canonical_ns"]
        row = dict(
            cid=cid,
            event=m["event_slug"],
            at_five=at_five.get(
                cid, {"state": "unknown_source_time", "displayed_usd": None}
            ),
            tokens=m["tokens"],
            outcomes=m["outcomes"],
            closed_winner=m["closed_winner"],
            settlement_observed_ms=m["observed_ms"] if m["closed_winner"] else None,
            full_canonical_ns=known,
            derived_no_depth_ns=known,
            full_direct_no_depth_ns=0,
            two_sided_ns=c["two_sided_ns"],
            yes_ask_ns=c["with_ask_ns"],
            derived_no_ask_ns=c["with_bid_ns"],
            unknown_ns=WINDOW - known,
            in_segment_scope_ns=c["subscribed_scope_ns"],
            yes_snapshots=c["messages_s"],
            depth_updates=c["messages_d"],
            side_trade_messages=c["messages_t"],
            direct_no_top_with_size=c["messages_m"],
            direct_no_bbo_only=c["messages_b"],
            simultaneous_top_match=c["mirror_top_match"],
            simultaneous_top_mismatch=c["mirror_top_mismatch"],
            control_without_same_time_comparison=c["mirror_top_unknown"],
        )
        rows.append(row)
    summary = {}
    for e in catalog["events"]:
        if e["family"] != family or e["slug"] == HEADLINES[family]:
            continue
        own = [r for r in rows if r["event"] == e["slug"]]
        summary[e["slug"]] = dict(
            scope_type=classify(e),
            at_five=summarize_five(own),
            markets=len(own),
            full_600s=sum(r["full_canonical_ns"] == WINDOW for r in own),
            full_600s_without_a_single_trade=sum(
                r["full_canonical_ns"] == WINDOW and r["side_trade_messages"] == 0
                for r in own
            ),
            with_depth_and_no_print=sum(
                r["full_canonical_ns"] > 0 and r["side_trade_messages"] == 0
                for r in own
            ),
            longest_known_depth_ns=max(
                (r["full_canonical_ns"] for r in own), default=None
            ),
            partial=sum(0 < r["full_canonical_ns"] < WINDOW for r in own),
            never_observed=sum(r["full_canonical_ns"] == 0 for r in own),
            always_two_sided=sum(r["two_sided_ns"] == WINDOW for r in own),
            ws_trade_messages=sum(r["side_trade_messages"] for r in own),
            simultaneous_top_matches=sum(r["simultaneous_top_match"] for r in own),
            simultaneous_top_mismatches=sum(
                r["simultaneous_top_mismatch"] for r in own
            ),
        )
    missing = holes(spans, start, stop)
    return dict(
        anchor=anchor,
        recorded_displayed_yes_at_5s=summarize_five(rows),
        start_ns=start,
        stop_exclusive_ns=stop,
        source_gaps_ns=missing,
        captured_source_ns=WINDOW - sum(b - a for a, b in missing),
        full_direct_no_depth_available=False,
        files=files,
        events=summary,
        per_market_sha256=sha256(raw(rows)).hexdigest(),
    ), rows


def panel_row(doc):
    latest = max(
        doc["candidates"], key=lambda c: c["first_observed"]["recv_ns"], default=None
    )
    last = None
    full = markets = None
    if latest:
        p = latest["first_observed"]
        w = next(w for w in doc["windows"] if w["anchor"] == p)
        last = dict(
            name=latest["name"],
            family=p["family"],
            cid=p["cid"],
            recv_ns=p["recv_ns"],
            yes_price=p["yes_price"],
        )
        full = sum(e["full_600s"] for e in w["events"].values())
        markets = sum(e["markets"] for e in w["events"].values())
    return dict(
        sealed_through_ns=doc["sealed_through_ns"],
        catalog_observed_ms=doc["catalog_observed_ms"],
        windows_observed=len(doc["windows"]),
        winner_tokens_confirmed=sum(
            len(s["yes_winners"]) for s in doc["settlement"].values()
        ),
        last_candidate=last,
        last_candidate_full_600s=full,
        last_candidate_side_markets=markets,
    )


def publish_panel(root, doc):
    row = panel_row(doc)
    if not row["sealed_through_ns"]:
        raise ValueError("no sealed recorder time")
    path = root / "annual-review.json"
    with (root / "annual-review.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if path.exists():
            older = json.loads(path.read_bytes())
            if any(
                older[k] > row[k] for k in ("sealed_through_ns", "catalog_observed_ms")
            ):
                return
        atomic(path, raw(row) + b"\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--catalog", type=Path)
    cli.add_argument(
        "--through-ns",
        type=int,
        help="exclusive segment-start cutoff for a reproducible seal set",
    )
    cli.add_argument(
        "--detail-dir",
        type=Path,
        help="also save per-market duration receipts as compressed JSON",
    )
    cli.add_argument(
        "--panel",
        action="store_true",
        help="publish the current full local pass to annual-review.json",
    )
    args = cli.parse_args()
    if args.panel and (
        args.catalog is not None
        or args.through_ns is not None
        or args.root.resolve() != ROOT.resolve()
    ):
        cli.error(
            "--panel requires the live default root and catalog and all available sealed segments"
        )
    home = args.root / "recorder"
    scans = index(
        home, args.root / "annual-index-v1", args.through_ns, incremental=args.panel
    )
    if args.panel:
        publish_spotify(args.root, scans)
    catpath = args.catalog or args.root / "catalog.json"
    cat_bytes = catpath.read_bytes()
    catalog = json.loads(
        gzip.decompress(cat_bytes) if catpath.suffix == ".gz" else cat_bytes
    )
    observed, settlements, retrospective = assemble(catalog, scans)
    anchors = {
        (c["first_observed"]["cid"], c["first_observed"]["recv_ns"]): c[
            "first_observed"
        ]
        for c in observed
    }
    for r in retrospective:
        p = r["first_observed_qualifying_in_protocol_window"]
        if p:
            anchors[(p["cid"], p["recv_ns"])] = p
    windows = []
    for (cid, wall), p in anchors.items():
        w, rows = study_window(home, scans, catalog, p)
        if args.detail_dir:
            name = f"{cid}-{wall}.json.gz"
            atomic(args.detail_dir / name, gzip.compress(raw(rows), mtime=0))
            w["detail_file"] = name
        windows.append(w)
    doc = dict(
        catalog_sha256=sha256(cat_bytes).hexdigest(),
        catalog_observed_ms=catalog["observed_ms"],
        through_ns=args.through_ns,
        segments=len(scans),
        segment_manifest_sha256=sha256(
            raw([(s["file"], s["sha256"]) for s in scans])
        ).hexdigest(),
        sealed_through_ns=max((s["confirmed_ns"] or 0 for s in scans), default=None),
        sender_release_time=None,
        headline_prints={
            f: sum(p["family"] == f for s in scans for p in s["prints"])
            for f in HEADLINES
        },
        candidates=observed,
        settlement=settlements,
        post_settlement=retrospective,
        windows=windows,
    )
    if args.panel:
        publish_panel(args.root, doc)
    print(json.dumps(doc, indent=2))


if __name__ == "__main__":
    main()
