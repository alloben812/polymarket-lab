"""Offline 06:40 UTC receipt for the Seattle NO offer and the later Central Park CLI."""

from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import zstandard

from latency.rewards import trades
from .annual_signals import universe
from .iem import parse_row, product_rows
from .precipitation_window import c12_minute
from .recorder import entries
from .seattle_cli_window import ROOT, prints_and_tops, readonly

START = int(datetime(2026, 12, 1, 6, 25, tzinfo=UTC).timestamp())
END = START + 15 * 60
PRODUCT = "202612010630-KOKX-CDUS41-CLINYC"


def central_park():
    home = ROOT / "iem"
    with closing(readonly(home / "evidence.sqlite")) as db:
        products = [
            r
            for r in product_rows(SimpleNamespace(conn=db))
            if r["pil"] == "CLINYC" and r["period"] == "NOVEMBER 30 2026"
        ]
        current = next(r for r in products if r["product_id"] == PRODUCT)
        previous = max(
            (
                r
                for r in products
                if r["first_text_seen_utc"] < current["first_text_seen_utc"]
            ),
            key=lambda r: r["first_text_seen_utc"],
        )
        (body_sha,) = db.execute(
            "SELECT p.body_sha FROM products x JOIN polls p ON p.id=x.poll WHERE x.product_id=? AND x.sha=?",
            (PRODUCT, current["text_sha256"]),
        ).fetchone()
    body = gzip.decompress(
        (home / "first-responses" / (body_sha + ".json.gz")).read_bytes()
    )
    if sha256(body).hexdigest() != body_sha:
        raise ValueError("incorrect first HTTP response")
    (raw,) = [
        r
        for r in json.loads(body)["results"]
        if parse_row("CLINYC", r)["product_id"] == PRODUCT
    ]
    parsed = parse_row("CLINYC", raw)
    text_hash = sha256(raw["data"].encode()).hexdigest()
    for r in (previous, current):
        if (
            sha256(
                (home / "products" / (r["text_sha256"] + ".txt")).read_bytes()
            ).hexdigest()
            != r["text_sha256"]
        ):
            raise ValueError("incorrect bulletin text")
    if (
        text_hash != current["text_sha256"]
        or parsed["precip_inches"] != current["precip_inches"]
    ):
        raise ValueError("raw response and recorded product differ")
    return dict(
        first_response_sha256=body_sha,
        current=current,
        previous_same_period={
            key: previous[key]
            for key in (
                "product_id",
                "first_text_seen_utc",
                "precip_inches",
                "text_sha256",
            )
        },
    )


def measure():
    first = json.loads(
        Path(__file__).with_name("seatac-cli-0221-20261201.json").read_bytes()
    )
    cid, no = (first["scope_market"][k] for k in ("condition_id", "no_token"))
    home = ROOT / "recorder"
    s = prints_and_tops(home, no, START * 10**9, END * 10**9)
    transitions = []
    for r in s["mirrored_eligible_changes"]:
        levels = r["eligible_mirrored_no_asks"]
        size = dict(levels).get("0.17", "0") if levels is not None else None
        if not transitions or size != transitions[-1]["size"]:
            transitions.append(dict(recv_ns=r["as_of_recv_ns"], size=size))
    ws_trades = []
    pair = None
    for seg in s["segments"]:
        for kind, when, _, payload in entries(home / "segments" / seg["file"]):
            if kind == "header":
                u = universe(home, payload)
                m = u.markets[u.market_index[u.tokens[no]["i"]]]
                now = {token: ("NO" if token == no else "YES") for token in m["tokens"]}
                if len(now) != 2 or no not in now or pair is not None and pair != now:
                    raise ValueError("token pair changed")
                pair = now
                sides = {u.tokens[t]["i"]: side for t, side in pair.items()}
            elif kind == "frame" and START * 10**9 <= when < END * 10**9:
                for tag, asset, venue, *body in payload:
                    if tag == "t" and asset in sides:
                        ws_trades.append(
                            dict(
                                recv_ns=when,
                                venue_ms=venue,
                                outcome=sides[asset],
                                side=body[0],
                                price=body[1],
                                shares=body[2],
                            )
                        )
    tape = ROOT.parent / "rewards"
    books = []
    completed = []
    unpublished = []
    public = []
    for tick in range(START // 60, END // 60):
        obs = c12_minute(
            tape / "minutes" / f"{tick}.jsonl.zst", tick, {t: cid for t in pair}
        )
        by_side = {pair[row["token"]]: row for row in obs["books"]}
        no_row = by_side.get("NO")
        books.append(
            dict(
                minute=tick,
                sha256=obs["sha256"],
                sides=sorted(by_side),
                faults=obs["routing_or_depth_faults"],
                no={
                    k: no_row[k] for k in ("received_ms", "best_ask", "best_ask_shares")
                }
                if no_row
                else None,
            )
        )
        p = trades.slot_path(tape, tick)
        data = p.read_bytes() if p.exists() else None
        slot = (
            json.loads(zstandard.ZstdDecompressor().decompress(data)) if data else None
        )
        if not slot or slot["sealed_at_ms"] > END * 1000:
            unpublished.append(tick)
            continue
        config = trades.market_tokens(tape, tick)
        if not (
            slot["minute"] == tick
            and slot["complete"]
            and slot["bracket_older_s"] < tick * 60
            and slot["bracket_latest_s"] >= (tick + 1) * 60
            and all(config.get(t) == cid for t in pair)
        ):
            raise ValueError("trade coverage or token identity missing")
        rows = [r for r in slot["rewarded_prints"] if r[1] == cid]
        if len(rows) != slot["counts"].get(cid, 0):
            raise ValueError("incomplete public trade attribution")
        completed.append(
            dict(minute=tick, sha256=sha256(data).hexdigest(), count=len(rows))
        )
        for ts, _, asset, side, price, shares in rows:
            public.append(
                dict(
                    second=ts,
                    outcome=pair[asset],
                    side=side,
                    price=price,
                    shares=shares,
                )
            )
    return dict(
        start_utc="2026-12-01T06:25:00Z",
        end_exclusive_utc="2026-12-01T06:40:00Z",
        nyc=central_park(),
        seattle=dict(
            condition_id=cid,
            subscribed_pair=pair,
            ws_segments=s["segments"],
            ws_gaps=s.get("depth_gaps", []),
            mirrored_size_at_017=transitions,
            direct_no_ws=[
                e
                for e in s["direct_no_events"]
                if e["type"] == "m" or e["type"] == "b" and e["values"][1] == "0.17"
            ],
            ws_trades_both_tokens=ws_trades,
            direct_minute_books=books,
            complete_trade_minutes_asof_cutoff=completed,
            unpublished_trade_minutes_asof_cutoff=unpublished,
            public_trades_in_complete_minutes=public,
            initial_paper_budget=first["continuous_5s_by_mark"]["first_causal_grid"][
                "single_50_usd_including_fee"
            ],
        ),
    )


if __name__ == "__main__":
    print(json.dumps(measure(), ensure_ascii=False, indent=2))
