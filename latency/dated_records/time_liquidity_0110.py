"""Verify three TIME release deadlines across two gaps and the added headline option."""

from decimal import Decimal
import gzip
import json
from pathlib import Path

from latency.book_gate.part_b_net import DATA, transfer_lock
from .annual_windows import quote_at_five
from .recorder import Depth, S
from .recorder_budget import sweep
from .spotify_gap_0832 import HOME, digest, entries, path, stamp, universe
from .time_gadi_dec02 import GAMMA as PREVIOUS_HEADLINE
from .time_headlines_dec01 import replay
from .time_release_dates_0039 import GAMMA as DEADLINES
from .time_release_books_0055 import IDS

GAMMA = Path(__file__).with_name("time-jason-lucia-0109-gamma.json.gz")
FILES = (
    "01796259300008358000",
    "01796259600000009000",
    "01796259900011943000",
    "01796260057394207000",
    "01796260175605288000",
)


def offer(depth):
    q = quote_at_five(depth)
    levels = depth.levels()
    route = sweep(1, levels["asks"]) if levels else []
    return dict(
        known=levels is not None,
        best_ask=q.get("best_ask"),
        debit=q["displayed_usd"],
        book_time=stamp(depth.last_ns),
        sweep=[[str(x) for x in r] for r in route],
    )


def report():
    assert (
        digest(GAMMA)
        == "3f6fd5ae78d53554c93b104ae35a7688062b7552e6d0bc7e12ea3337ab02ce98"
    )
    assert (
        digest(PREVIOUS_HEADLINE)
        == "3827ac7b1f78bcdf027a65d52c8666101f7fdc6fea04b41620eaa947f848dfea"
    )
    assert (
        digest(DEADLINES)
        == "fb21e9bc85b509332145baf8593d713521505f5ce0557674d0a6c759613cd435"
    )
    pages = json.loads(gzip.decompress(GAMMA.read_bytes()))
    event = pages[0]["event"]
    (new_market,) = event["markets"]
    assert (
        event == pages[1]["event"] and event["id"] == "528018" and not event["closed"]
    )
    assert (
        new_market["id"] == "7549255"
        and new_market["acceptingOrders"]
        and not new_market["closed"]
    )
    old = json.loads(gzip.decompress(PREVIOUS_HEADLINE.read_bytes()))[0]["event"]
    main = replay(
        new_market, FILES[-2:], set(old["condition_ids"]), set(event["condition_ids"])
    )
    contracts = json.loads(gzip.decompress(DEADLINES.read_bytes()))[0]["event"][
        "markets"
    ]
    watched = {m["conditionId"]: m for m in contracts if m["id"] in IDS}
    watched[new_market["conditionId"]] = new_market
    rows = {
        c: dict(
            first_50=None,
            check_5s=None,
            updates_to_5s={},
            first_loss_50=None,
            max_debit="0",
            trades=[],
        )
        for c in watched
    }
    starts = {}
    gaps = []
    seeds = {}
    last_only = None
    session = confirmed = wire_since = None
    fresh = False
    for n in FILES:
        for kind, w, _, e in entries(path(n)):
            if kind == "header":
                fresh = e["session"] != session
                if session is not None:
                    if fresh:
                        assert not e["checkpoints"] and e["session"] == w
                        wire_since = confirmed
                    else:
                        assert confirmed == w
                session = e["session"]
                scope = universe(HOME, e)
                refs = {}
                for m in scope.markets:
                    c = m["condition_id"]
                    if c not in watched:
                        continue
                    assert m["tokens"] == json.loads(watched[c]["clobTokenIds"]) and m[
                        "outcomes"
                    ] == ["Yes", "No"]
                    for t, s in zip(m["tokens"], m["outcomes"], strict=True):
                        refs[scope.tokens[t]["i"]] = c, s
                if fresh:
                    depths = {c: Depth() for c in watched}
                    seeds[stamp(session)] = {}
                    for i, v, last, top, bids, asks in e["checkpoints"]:
                        if i in refs and refs[i][1] == "Yes":
                            depths[refs[i][0]] = Depth(
                                [dict(bids), dict(asks)], v, last, top
                            )
            if kind in ("frame", "heartbeat"):
                if wire_since is not None:
                    gaps.append((wire_since, w))
                    wire_since = None
                for c, start in starts.items():
                    if rows[c]["check_5s"] is None and w > start + 5 * S:
                        assert start >= session
                        rows[c]["check_5s"] = dict(
                            as_of=stamp(start + 5 * S), **offer(depths[c])
                        )
            if kind == "frame":
                changed = set()
                for upd in e:
                    tag, i = upd[:2]
                    if i not in refs:
                        continue
                    c, side = refs[i]
                    if c in starts and starts[c] < w <= starts[c] + 5 * S:
                        key = f"{side}/{tag}"
                        counts = rows[c]["updates_to_5s"]
                        counts[key] = counts.get(key, 0) + 1
                    if tag == "t":
                        rows[c]["trades"].append([stamp(w), side, *upd[3:6]])
                    if tag in ("s", "d") and side == "Yes":
                        depths[c].apply(upd, w)
                        changed.add(c)
                    if tag == "m" and side == "No":
                        seeds[stamp(session)].setdefault(c, {}).setdefault(
                            "No", stamp(w)
                        )
                for c in changed:
                    q = quote_at_five(depths[c])
                    r = rows[c]
                    size = Decimal(q["displayed_usd"] or 0)
                    if q["displayed_usd"] is not None:
                        seeds[stamp(session)].setdefault(c, {}).setdefault(
                            "Yes", stamp(w)
                        )
                    if size > Decimal(r["max_debit"]):
                        r["max_debit"] = str(size)
                    if size >= 50 and r["first_50"] is None:
                        starts[c] = w
                        r["first_50"] = dict(utc=stamp(w), **offer(depths[c]))
                    elif (
                        c in starts
                        and q["displayed_usd"] is not None
                        and size < 50
                        and r["first_loss_50"] is None
                    ):
                        r["first_loss_50"] = dict(utc=stamp(w), **offer(depths[c]))
            if kind == "end":
                confirmed = e["confirmed_ns"]
                last_only = {c: offer(book) for c, book in depths.items()}
    known_gaps = [
        json.loads(line) for line in (HOME / "gaps.jsonl").read_bytes().splitlines()
    ]
    gap_rows = []
    for end, start in gaps:
        gs, ge = [r for r in known_gaps if r["since_ns"] == end]
        assert ge["end_ns"] == start and gs["reason"] == ge["reason"]
        gap_rows.append([stamp(end), stamp(start), start - end, gs["reason"]])
    assert len(gap_rows) == 2
    return dict(
        main=main,
        listings=[
            [stamp(p["received_ms"] * 10**6), p["response_sha256"]] for p in pages
        ],
        names={c: m["groupItemTitle"] for c, m in watched.items()},
        rows=rows,
        gaps=gap_rows,
        seeds=seeds,
        through=stamp(confirmed),
        last_books=last_only,
        sha256={n: digest(path(n)) for n in FILES},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), sort_keys=True, ensure_ascii=False, indent=2))
