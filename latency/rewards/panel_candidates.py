"""Public reward candidates for the ten-minute status export. Reads sealed local inputs only."""

from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3
import time
import zlib

from zstandard import ZstdError

from .capture import records
from .quoter_selection import read_snapshot
from .quoter_store import unpack

MINUTE = 60_000
MAX_BOOK_AGE_MS = 2 * MINUTE
MAX_RANKINGS = 7 * 24 + 1
INPUT_ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    OverflowError,
    IndexError,
    zlib.error,
    ZstdError,
)


def utc(ms):
    if ms is None:
        return None
    return (
        datetime.fromtimestamp(ms / 1000, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def question_names(path, selected):
    if not selected:
        return {}
    result = {}
    with records(path, skip_books=True) as rows:
        for r in rows:
            if r["type"] not in ("multi", "gamma", "fallback"):
                continue
            for m in r["markets"]:
                cid = m.get("conditionId") or m.get("condition_id")
                title = m.get("question")
                if cid in selected and isinstance(title, str) and title.strip():
                    result[cid] = title
    return result


def fresh_book(r, now):
    return all(
        v is not None and 0 <= now - v <= MAX_BOOK_AGE_MS
        for v in (r.get("book_first_ms"), r.get("book_ms"))
    )


def display_row(cid, r, now, names):
    fresh = fresh_book(r, now)
    pair = fresh and r.get("pair_inside") is True and (r.get("own") or 0) > 0
    observed = r.get("observed_competitor") if fresh else None
    share = r.get("share") if pair else None
    rate = r.get("rate")
    return dict(
        condition_id=cid,
        question=names.get(cid),
        market_slug=r.get("slug"),
        daily_rate_usd=rate,
        min_shares=r.get("size"),
        band_cents=r.get("band_cents"),
        book_first_utc=utc(r.get("book_first_ms")),
        book_utc=utc(r.get("book_ms")),
        book_fresh=fresh,
        observed_competitor=observed,
        empty_band=observed == 0 if observed is not None else None,
        quote_competitor=r.get("competitor") if pair else None,
        quote_own_score=r.get("own") if pair else None,
        quote_share=share,
        estimated_daily_reward_usd=rate * share if share is not None else None,
        collateral_usd=r.get("collateral") if pair else None,
        reward_per_collateral=r.get("rank_score") if pair else None,
        yes_bid=r.get("yes_bid") if pair else None,
        no_bid=r.get("no_bid") if pair else None,
        current_market_active=r.get("active"),
        market_end_utc=utc(r.get("end_ms")),
        meets_basket_filters=r.get("eligible") if r else None,
        selection_exclusion=r.get("reason"),
        entered_basket_utc=None,
    )


def rank_and_summary(markets, now, listing_complete):
    ranked = []
    counts = Counter()
    for cid, r in markets.items():
        fresh = fresh_book(r, now)
        if (
            fresh
            and r.get("pair_inside")
            and (r.get("own") or 0) > 0
            and r.get("rank_score") is not None
        ):
            ranked.append(cid)
        if r["rate"] < 20:
            continue
        counts["rate_ge_20"] += 1
        comp = r.get("observed_competitor") if fresh else None
        if comp is None:
            counts["unknown"] += 1
            continue
        counts["known"] += 1
        for key, ok in (("zero", comp == 0), ("lt10", comp < 10)):
            if ok:
                counts[key] += 1
                counts[key + "_pool"] += r["rate"]
    ranked.sort(key=lambda cid: (-markets[cid]["rank_score"], cid))
    # With no measured scores an apparent zero pool is uninformative.
    known = counts["known"] > 0 or (listing_complete and not counts["rate_ge_20"])
    return ranked, dict(
        rate_ge_20=counts["rate_ge_20"],
        known_scores=counts["known"],
        unknown_scores=counts["unknown"],
        zero_markets=counts["zero"] if known else None,
        zero_pool_usd_day=counts["zero_pool"] if known else None,
        lt10_markets=counts["lt10"] if known else None,
        lt10_pool_usd_day=counts["lt10_pool"] if known else None,
    )


def local_basket(root, now):
    tick = now // MINUTE
    target = root / "quoter" / "paper.sqlite"
    basket = dict(
        state="unavailable",
        decision_utc=None,
        committed_utc=None,
        ranked_utc=None,
        last_accounted_utc=None,
        accounted_print_seal_utc=None,
        rows=[],
        reason=None,
    )
    if not target.exists():
        return basket
    db = sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        last = db.execute(
            "SELECT minute,observed_ms,reason,payload FROM decisions WHERE minute<=? AND observed_ms<=? ORDER BY minute DESC LIMIT 1",
            (tick, now),
        ).fetchone()
        if not last:
            return basket
        minute, committed, reason, packed = last
        decision = unpack(packed)
        selection = decision["ranked_minute"]
        membership = {c: None for c in decision["roster"]}
        remaining = set(membership)
        rank = selection
        campaign = json.loads((root / "quoter" / "campaign.json").read_text())[
            "start_minute"
        ]
        # Rosters can only change at a committed ranking. Jump over minutes with the same hourly roster.
        for _ in range(MAX_RANKINGS):
            if not remaining or rank < campaign:
                break
            if rank == campaign:
                membership.update(dict.fromkeys(remaining, rank))
                break
            prior = db.execute(
                "SELECT payload FROM decisions WHERE minute=?", (rank - 1,)
            ).fetchone()
            if not prior:
                break
            old = unpack(prior[0])
            joined = remaining - set(old["roster"])
            membership.update(dict.fromkeys(joined, rank))
            remaining -= joined
            if not 0 <= old["ranked_minute"] < rank:
                break
            rank = old["ranked_minute"]
        # The latest sealed minute can lag the decision while print coverage is verified.
        accounted = None
        for t, raw, audit in db.execute(
            "SELECT minute,records,audit FROM accounted WHERE minute<? ORDER BY minute DESC LIMIT 5",
            (tick,),
        ):
            a = unpack(audit)
            seal = a.get("print_sealed_ms")
            if seal is None or seal <= now:
                accounted = t, unpack(raw), seal
                break
        paper = {
            cid: {k: dict(placed=None, quote=None, sample=None) for k in ("P", "O")}
            for cid in membership
        }
        if accounted:
            t, entries, seal = accounted
            basket.update(
                last_accounted_utc=utc(t * MINUTE), accounted_print_seal_utc=utc(seal)
            )
            for per_market in paper.values():
                for per_model in per_market.values():
                    per_model["placed"] = False
            for entry in entries:
                if entry["cid"] not in paper or entry["kind"] not in (
                    "quote",
                    "sample",
                ):
                    continue
                v = paper[entry["cid"]][entry["model"]]
                if entry["kind"] == "quote":
                    v.update(
                        placed=True,
                        quote=dict(
                            placed_utc=utc(entry["ts_ms"]),
                            size=entry["size"],
                            yes_bid=entry["prices"][0] if entry["live"][0] else None,
                            no_bid=entry["prices"][1] if entry["live"][1] else None,
                        ),
                    )
                else:
                    reward = entry.get("reward_usd")
                    v["sample"] = dict(
                        sample_utc=utc(entry["ts_ms"]),
                        book_utc=utc(entry.get("book_ms")),
                        status=entry["status"],
                        competitor=entry.get("competitor"),
                        share=entry.get("share"),
                        daily_rate_usd=entry.get("rate"),
                        estimated_daily_reward_usd=reward * 1440
                        if reward is not None
                        else None,
                    )
        proposed = {r["cid"] for r in decision["rows"] if r.get("eligible")}
        basket.update(
            state="current" if minute == tick else "last_known",
            reason=reason,
            decision_utc=utc(minute * MINUTE),
            committed_utc=utc(committed),
            ranked_utc=utc(selection * MINUTE),
            rows=[
                dict(
                    condition_id=cid,
                    entered_basket_utc=utc(r * MINUTE if r is not None else None),
                    eligible_in_committed_decision=cid in proposed,
                    models_last_accounted_minute=paper[cid],
                )
                for cid, r in membership.items()
            ],
        )
        return basket
    finally:
        db.close()


def build_candidates(root: Path, now_ms=None):
    """Build JSON-ready reward_candidates with one read-only C-12 snapshot and one C-13 DB transaction."""
    root = Path(root)
    now = time.time_ns() // 1_000_000 if now_ms is None else int(now_ms)
    current = now // MINUTE
    try:
        basket = local_basket(root, now)
    except (*INPUT_ERRORS, sqlite3.Error) as exc:
        basket = dict(state="unavailable", rows=[], reason=type(exc).__name__)
    blank_summary = dict.fromkeys(
        (
            "rate_ge_20",
            "known_scores",
            "unknown_scores",
            "zero_markets",
            "zero_pool_usd_day",
            "lt10_markets",
            "lt10_pool_usd_day",
        )
    )
    out = dict(
        schema_version=1,
        as_of_utc=utc(now),
        snapshot_state="missing",
        snapshot_minute_utc=None,
        snapshot_completed_utc=None,
        listed_markets=None,
        rankable_markets=None,
        listing_complete=None,
        books_complete=None,
        listing_clean=None,
        top20=[],
        summary=blank_summary,
        basket=basket,
        method=dict(
            quote="minimum two-sided shares at v/2, rounded away from the adjusted midpoint",
            ranking="daily_rate_usd * quote_share / collateral_usd; all scored listed pairs",
            empty_band="observed_competitor before our quote; lt10 includes zero; unknown excluded",
            estimates="hypothetical daily rate at one book; model receipt under models_last_accounted_minute",
            freshness_seconds=MAX_BOOK_AGE_MS // 1000,
            refresh_seconds=600,
            membership_lookback_rankings=MAX_RANKINGS,
        ),
    )
    markets = {}
    ranked = []
    names = {}
    for tick in range(current, current - 3, -1):
        slot = root / "slots" / f"{tick}.json"
        if not slot.is_file():
            continue
        try:
            receipt = json.loads(slot.read_bytes())
            finished = receipt.get("finished_ms")
            if not isinstance(finished, int) or finished > now:
                continue
            out.update(
                snapshot_minute_utc=utc(tick * MINUTE),
                snapshot_completed_utc=utc(finished),
            )
            if tick // 1440 != current // 1440 or now - finished > MAX_BOOK_AGE_MS:
                out["snapshot_state"] = "stale_or_previous_day"
                break
            path = root / "minutes" / f"{tick}.jsonl.zst"
            snap = read_snapshot(path, tick, now)
            if snap["completed_ms"] != finished:
                raise ValueError("slot and snapshot completion differ")
            markets = snap["markets"]
            ranked, summary = rank_and_summary(markets, now, snap["list_complete"])
            ids = set(ranked[:20]) | {r["condition_id"] for r in basket["rows"]}
            names = question_names(path, ids)
            out.update(
                snapshot_state="observed"
                if snap["list_complete"]
                else "partial_listing",
                listed_markets=len(markets),
                rankable_markets=len(ranked),
                listing_complete=snap["list_complete"],
                listing_clean=snap["list_clean"],
                books_complete=snap["books_complete"],
                summary=summary,
            )
            break
        except INPUT_ERRORS as exc:
            out.update(
                snapshot_state="invalid_or_unavailable",
                snapshot_error=type(exc).__name__,
            )
            markets, ranked, names = {}, [], {}
            continue
    if out["snapshot_state"] == "missing":
        last = []
        for status in (root / "status.json", root / "quoter" / "capture-status.json"):
            try:
                receipt = json.loads(status.read_bytes()).get("last") or {}
                stamp = receipt.get("finished_ms")
                minute = receipt.get("minute")
                if (
                    type(stamp) is int
                    and type(minute) is int
                    and 0 < stamp <= now
                    and now - stamp > MAX_BOOK_AGE_MS
                ):
                    last.append((stamp, minute))
            except INPUT_ERRORS:
                continue
        if last:
            stamp, minute = max(last)
            out.update(
                snapshot_state="stale_or_previous_day",
                snapshot_minute_utc=utc(minute * MINUTE),
                snapshot_completed_utc=utc(stamp),
            )
    entered = (
        {r["condition_id"]: r["entered_basket_utc"] for r in basket["rows"]}
        if basket["state"] == "current"
        else {}
    )
    out["top20"] = [
        {
            **display_row(cid, markets[cid], now, names),
            "rank": i,
            "entered_basket_utc": entered.get(cid),
        }
        for i, cid in enumerate(ranked[:20], 1)
    ]
    basket["rows"] = [
        {
            **display_row(
                r["condition_id"], markets.get(r["condition_id"], {}), now, names
            ),
            **r,
        }
        for r in basket["rows"]
    ]
    return out
