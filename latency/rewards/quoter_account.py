"""Score previously committed intentions on sealed public prints, in event-time order."""

import json
from collections import Counter
import time

import zstandard

from latency.run import write_json
from .quoter import MINUTE, now_ms, read, stamp
from .quoter_engine import initial_state, step, summary, watched
from .quoter_selection import read_snapshot
from .quoter_store import coverage, get, pack, put, unpack, period_coverage
from .quoter_probe import read_sample
from .quoter_variants import verify_intents
from .quoter_settlement import record_interest, sealed_events

GRACE = 20 * MINUTE


def source(root, tick, watch):
    path = root / "minutes" / f"{tick}.jsonl.zst"
    receipt = read(root / "slots" / f"{tick}.json", {})
    if not path.exists() or not receipt.get("finished_ms"):
        return dict(markets={}, breadth={}, list_complete=False)
    return read_snapshot(
        path,
        tick,
        receipt["finished_ms"],
        watch=watch,
    )


def print_receipt(root, tick):
    path = root / "trades" / f"{tick}.json.zst"
    if not path.exists():
        return None
    with path.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as r:
        d = json.load(r)
    if int(d["minute"]) != tick or not d.get("complete"):
        raise ValueError("invalid public print receipt")
    return d


def market_at(snapshots, cid, asof, max_age):
    rows = [s["markets"].get(cid) for s in snapshots]
    candidates = [
        r
        for r in rows
        if r
        and r.get("mid") is not None
        and r.get("yes_book")
        and 0 <= asof - r["book_ms"] <= max_age
    ]
    return max(candidates, key=lambda r: r["book_ms"], default={})


def events_for(tick, decision, token_map, watch, snapshots, prints, targeted=None):
    t = tick * MINUTE
    events = []
    for cid in sorted(watch):
        r = market_at(snapshots, cid, t, MINUTE)
        events.append(
            dict(
                kind="mark",
                ts_ms=t,
                cid=cid,
                mid=r.get("mid"),
                book_ms=r.get("book_ms"),
            )
        )
    events.append(dict(kind="refresh", ts_ms=t, markets=decision["rows"]))
    samples = {}
    for row in decision["rows"]:
        cid = row["cid"]
        r = market_at(snapshots, cid, t + 30_000, 90_000)
        probe = (targeted or {}).get(cid)
        if probe and (r.get("book_ms") or 0) < probe["book_ms"] <= t + 30_000:
            r = {**r, **probe}
        samples[cid] = dict(
            kind="sample",
            ts_ms=t + 30_000,
            cid=cid,
            report_band_sides=True,
            yes_book=r.get("yes_book"),
            book_ms=r.get("book_ms"),
            valid=bool(r),
            minimum=r.get("size") or row["size"],
            band_cents=r.get("band_cents") or row["band_cents"],
        )
    counts = Counter()
    marginal = []
    if prints is not None:
        for i, p in enumerate(reversed(prints["rewarded_prints"])):
            ts, cid, token, side, price, size = p
            if cid not in watch or token not in token_map.get(cid, []):
                continue
            counts[cid] += 1
            when = int(ts) * 1000
            if not t <= when < t + MINUTE:
                raise ValueError("print outside sealed minute")
            if when == t:
                marginal.append(cid)
                continue
            events.append(
                dict(
                    kind="trade",
                    ts_ms=when,
                    venue_ms=when,
                    cid=cid,
                    outcome=token_map[cid].index(token),
                    side=side.upper(),
                    price=float(price),
                    size=float(size),
                    trade_id=f"{tick}-{i}",
                )
            )
    incomplete = sorted(
        cid
        for cid in watch
        if prints is None or counts[cid] != prints["counts"].get(cid, 0)
    )
    for cid in incomplete:
        events.append(
            dict(
                kind="gap",
                ts_ms=t + 1,
                start_ms=t,
                cid=cid,
                reason="unverified_print_coverage",
            )
        )
    events.extend(samples.values())
    # At a tied publication second a qualifying print removes a side before the sample.
    events.sort(key=lambda e: e["ts_ms"])
    return events, dict(
        unmatched_markets=incomplete,
        boundary_prints_ignored=len(marginal),
        public_prints_available=prints is not None,
        print_sealed_ms=prints.get("sealed_at_ms") if prints else None,
    )


def pending(db, plan):
    done = db.execute("SELECT max(minute) FROM accounted").fetchone()[0]
    tick = plan["start_minute"] if done is None else done + 1
    if now_ms() < (tick + 1) * MINUTE:
        return None
    raw = db.execute("SELECT payload FROM decisions WHERE minute=?", (tick,)).fetchone()
    if not raw:
        return None
    return tick, raw[0]


def work_for(db, raw):
    plan_row = unpack(raw)
    state = get(db, "account", None) or initial_state(200)
    tokens = get(db, "tokens", {})
    tokens.update({r["cid"]: r["tokens"] for r in plan_row["rows"]})
    watch = watched(state) | {r["cid"] for r in plan_row["rows"]}
    return plan_row, state, tokens, watch


def advance_accounts(root, conns, accounts):
    groups = {}
    for name, db in conns.items():
        ready = pending(db, accounts[name][1])
        if ready:
            tick, work = ready
            groups.setdefault(tick, {})[name] = work
    for tick, group in sorted(groups.items()):
        end = (tick + 1) * MINUTE
        prints = print_receipt(root, tick)
        if (
            prints is None or not (root / "slots" / f"{tick}.json").exists()
        ) and now_ms() < end + GRACE:
            continue
        group = {name: work_for(conns[name], blob) for name, blob in group.items()}
        watch = set().union(*(work[3] for work in group.values()))
        prev = source(root, tick - 1, watch)
        current = source(root, tick, watch)
        home = root / "quoter"
        targeted = read_sample(home, tick)
        for name, work in group.items():
            commit_minute(
                conns[name], home, name, tick, work, prev, current, prints, targeted
            )
        return True
    return False


def advance(db, root, plan):
    return advance_accounts(root, {"A": db}, {"A": (root / "quoter", plan)})


def commit_minute(db, home, strategy, tick, work, prev, current, prints, targeted):
    plan_row, state, tokens, watch = work
    end = (tick + 1) * MINUTE
    events, audit = events_for(
        tick, plan_row, tokens, watch, [prev, current], prints, targeted
    )
    events.extend(sealed_events(home, state, tick, tokens, track_fills=strategy != "A"))
    events.sort(key=lambda e: (e["ts_ms"], e["kind"] != "settle"))
    audit["targeted_pairs_before_cutoff"] = sum(
        r["cid"] in targeted for r in plan_row["rows"]
    )
    logs = []
    for event in events:
        logs.extend(step(state, event))
    audit.update(inputs=events, summary=summary(state, end - 1))
    with db:
        if strategy == "A":
            coverage(db, tick, current)
        else:
            # Universe churn is recorded once by A. B/V keep the same observed breadth.
            db.execute(
                "INSERT INTO breadth VALUES (?,?,?)",
                (
                    tick,
                    bool(current.get("list_complete")),
                    pack(current.get("breadth", {})),
                ),
            )
        db.execute(
            "INSERT INTO accounted VALUES (?,?,?)", (tick, pack(logs), pack(audit))
        )
        put(db, "account", state)
        put(db, "tokens", tokens)
        record_interest(
            db,
            tick,
            current,
            plan_row["rows"],
            state,
            tokens,
            track_fills=strategy != "A",
        )
    return True


def verify(db):
    verify_intents(db)
    state = initial_state(200)
    n = 0
    for tick, raw, audit in db.execute(
        "SELECT minute,records,audit FROM accounted ORDER BY minute"
    ):
        info = unpack(audit)
        records = [r for event in info["inputs"] for r in step(state, event)]
        replayed = summary(state, (tick + 1) * MINUTE - 1)
        for model in replayed:
            # The initial receipts predate this inventory breakdown; all their original
            # fields, including the aggregate inventory cost, are still compared exactly.
            if "open_inventory" not in info["summary"][model]:
                replayed[model].pop("open_inventory", None)
        if records != unpack(raw) or replayed != info["summary"]:
            raise ValueError(f"paper replay differs in minute {tick}")
        n += 1
    return dict(
        verified_minutes=n,
        state_matches=state == (get(db, "account", None) or initial_state(200)),
    )


def report(
    db,
    start,
    end,
    *,
    campaign_start=None,
    variant="A",
    universe_db=None,
    rewards_root=None,
):
    if end * MINUTE > now_ms():
        raise ValueError("reporting window still open")
    totals = Counter()
    market_rows = {}
    placements = {}
    for tick, raw, audit in db.execute(
        "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
        (start, end),
    ):
        totals["accounted_minutes"] += 1
        a = unpack(audit)
        totals["minutes_with_prints"] += a["public_prints_available"]
        totals["boundary_prints_ignored"] += a["boundary_prints_ignored"]
        if rewards_root is not None:
            placements[tick] = {"P": 0, "O": 0}
        for r in unpack(raw):
            key = (r["model"], r["cid"])
            s = market_rows.setdefault(key, Counter())
            s[r["kind"]] += 1
            if rewards_root is not None and r["kind"] == "quote":
                placements[tick][r["model"]] += 1
            if r["kind"] == "sample":
                if r["reward_usd"] is not None:
                    s["gross_model_reward_usd"] += r["reward_usd"]
                age = r["ts_ms"] - r["book_ms"] if r.get("book_ms") else None
                if age is not None:
                    s["book_age_sum_ms"] += age
                    s["observed_reward_books"] += 1
    last = db.execute(
        "SELECT minute,audit FROM accounted WHERE minute<? ORDER BY minute DESC LIMIT 1",
        (end,),
    ).fetchone()
    decisions = dict(
        db.execute(
            "SELECT reason,count(*) FROM decisions WHERE minute>=? AND minute<? GROUP BY reason",
            (start, end),
        )
    )
    universe = period_coverage(db if universe_db is None else universe_db, start, end)
    doc = dict(
        start_utc=stamp(start * MINUTE),
        end_exclusive_utc=stamp(end * MINUTE),
        last_accounted_utc=stamp((last[0] + 1) * MINUTE) if last else None,
        minutes_expected=end - start,
        decisions=decisions,
        coverage=dict(totals),
        universe=universe,
        account_at_end=unpack(last[1])["summary"] if last else None,
        selected_markets_in_period=[
            dict(model=k[0], cid=k[1], **v) for k, v in sorted(market_rows.items())
        ],
        payout_observed=False,
    )
    if campaign_start is not None:
        from .quoter_report import build_report

        detail = build_report(
            db,
            start,
            end,
            campaign_start=campaign_start,
            variant=variant,
            universe=universe,
        )
        if (
            variant == "A"
            and start == campaign_start
            and detail["accounted_minutes"] == end - start
            and any(m["samples_without_side_fields"] for m in detail["models"].values())
        ):
            from .quoter_band_replay import replay

            checked = replay(db, start, end - start)
            for name, bands in checked.pop("models").items():
                detail["models"][name]["band_at_sample"] = bands
            detail["band_replay"] = checked
        if rewards_root is not None:
            from .age_spread import breakdown
            from .exit_depth import report_exit_depth
            from .quoter_report import decision_diagnostics

            detail["decision_diagnostics"] = decision_diagnostics(
                db, start, end, placements
            )
            if end - start == 1440:
                from .selection_capital import report as selection_capital

                detail["selection_capital"] = selection_capital(
                    db, start, end, campaign_start=campaign_start, variant=variant
                )
            detail["quote_age_spread"] = breakdown(db, start, end, root=rewards_root)
            detail["exit_depth"] = report_exit_depth(
                rewards_root, detail["models"], end
            )
        doc["period_detail"] = detail
    return doc


def campaign_day(campaign_start, day):
    if day < 1:
        raise ValueError("campaign day must be positive")
    start = campaign_start + (day - 1) * 1440
    return start, start + 1440


def write_reports(db, home, plan, universe_db=None, *, rewards_root=None):
    start = plan["start_minute"]
    elapsed = int(time.time() // 60) - start
    spans = ([(start, start + 360, "6h")] if elapsed >= 360 else []) + [
        (*campaign_day(start, d), f"day-{d}")
        for d in range(1, elapsed // 1440 + 1)
    ]
    for first, last, name in spans:
        path = home / "reports" / (name + ".json")
        prior = read(path, {})
        current_report = "competition_observed_minutes" in prior.get("universe", {})
        if rewards_root is not None:
            current_report = current_report and "decision_diagnostics" in prior.get(
                "period_detail", {}
            )
        if name.startswith("day-") and rewards_root is not None:
            current_report = current_report and "selection_capital" in prior.get("period_detail", {})
        if (
            current_report
            and path.with_suffix(".md").is_file()
            and prior.get("coverage", {}).get("accounted_minutes") == last - first
        ):
            continue
        latest = db.execute("SELECT max(minute) FROM accounted").fetchone()[0]
        if (
            current_report
            and path.with_suffix(".md").is_file()
            and prior.get("last_accounted_utc")
            == (
                stamp((min(latest, last - 1) + 1) * MINUTE)
                if latest is not None
                else None
            )
        ):
            continue
        from .quoter_report import render_markdown
        from latency.run import write_text

        path.parent.mkdir(exist_ok=True)
        doc = report(
            db,
            first,
            last,
            campaign_start=start,
            variant=plan.get("strategy", "A"),
            universe_db=universe_db,
            rewards_root=rewards_root,
        )
        write_text(path.with_suffix(".md"), render_markdown(doc["period_detail"]))
        write_json(path, doc)
