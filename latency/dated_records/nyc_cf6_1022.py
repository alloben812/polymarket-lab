"""Compare the first complete November Central Park CF6 with the contract and recorded books."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
from types import SimpleNamespace
import zlib

import zstandard

from latency.rewards import trades
from .annual_signals import universe
from .iem import product_rows
from .precipitation_registry import bin_result
from .recorder import entries, replay
from .seattle_cli_window import REGISTRY, ROOT, publications, readonly, selected
from .weather_0640 import central_park


PRODUCT = "202612011010-KOKX-CXUS51-CF6NYC"
PREVIOUS_CF6 = "474d63ce07560eaa77771f2cc9d3eee2f8bfd5b7d33fd9f2ab742425a3f4f0bf"
PAGE_SHA = "da1ab41c59e3b76e156c3bdaac568d28c0133f922ce64598d410ad576f4dbe13"
NS = 10**9
START, END = 1796120100, 1796120700  # [10:15, 10:25), UTC.


def cf6(sha):
    raw = (ROOT / "iem/products" / (sha + ".txt")).read_bytes()
    if sha256(raw).hexdigest() != sha:
        raise ValueError("CF6 text checksum mismatch")
    text = raw.decode()
    daily = {}
    for line in text.splitlines():
        if re.match(r"^\s*\d{1,2}(?:\s+-?\d+){6}\s+(?:\d+\.\d+|T)\s", line):
            fields = line.split()
            daily[int(fields[0])] = fields[7]
    (summary,) = [
        line.split()[5] for line in text.splitlines() if line.startswith("SM ")
    ]
    if sorted(daily) != list(range(1, max(daily) + 1)) or sum(
        Decimal(x) for x in daily.values() if x != "T"
    ) != Decimal(summary):
        raise ValueError("missing day or precipitation sum differs from CF6")
    return dict(
        text_sha256=sha,
        day_count=len(daily),
        day_30_inches=daily.get(30),
        total_inches=summary,
        preliminary_header="PRELIMINARY LOCAL CLIMATOLOGICAL DATA" in text,
        final_footer="#FINAL-11-26#" in text,
        trace_days=[k for k, v in daily.items() if v == "T"],
    )


def gamma(legs):
    path = Path(__file__).with_name("nyc-cf6-gamma-1007.json.gz")
    raw = gzip.decompress(path.read_bytes())
    if sha256(raw).hexdigest() != PAGE_SHA:
        raise ValueError("saved normalized Gamma page checksum mismatch")
    page = json.loads(raw)
    (evt,) = [e for e in page["events"] if str(e["id"]) == "1283559"]
    with closing(readonly(ROOT / "settlement-history.sqlite")) as db:
        ms, digest, compressed = db.execute(
            """SELECT o.received_ms,o.state_sha256,s.content_zlib FROM observations o JOIN states s
               ON o.state_sha256=s.sha256 WHERE event_id=? AND received_ms<? ORDER BY received_ms DESC LIMIT 1""",
            ("1283559", page["received_ms"]),
        ).fetchone()
    old = zlib.decompress(compressed)
    if sha256(old).hexdigest() != digest:
        raise ValueError("previous direct Gamma state checksum mismatch")
    before = {m["conditionId"]: m for m in json.loads(old)["markets"]}
    current = {m["conditionId"]: m for m in evt["markets"]}
    if current.keys() != before.keys() or set(current) != {
        m["condition_id"] for m in legs
    }:
        raise ValueError("Gamma market set changed")
    states = {}
    for leg in legs:
        cid = leg["condition_id"]
        m, prev = current[cid], before[cid]
        if (
            json.loads(m["clobTokenIds"]) != [leg["yes_token"], leg["no_token"]]
            or json.loads(m["outcomes"]) != ["Yes", "No"]
            or sha256(m["description"].encode()).hexdigest() != leg["rules_sha256"]
        ):
            raise ValueError("changed token pair or settlement rules")
        states[cid] = dict(
            earlier_uma_status=prev.get("umaResolutionStatus"),
            earlier_closed=prev["closed"],
            closed=m["closed"],
            uma_status=m.get("umaResolutionStatus"),
            binary_winner=bin_result(m),
            indicative_yes_no_prices=json.loads(m["outcomePrices"]),
        )
    return dict(
        normalized_page_sha256=PAGE_SHA,
        response_sha256=page["response_sha256"],
        received_ms=page["received_ms"],
        earlier_direct_ms=ms,
        earlier_direct_state_sha256=digest,
        legs=states,
    )


def books(legs, mark):
    out = {}
    for m in legs:
        no, yes = [
            replay(ROOT / "recorder", m[k], mark) for k in ("no_token", "yes_token")
        ]
        if (
            no["state"] != "observed"
            or yes["state"] != "observed"
            or not no["mirror"]
            or yes["mirror"]
        ):
            raise ValueError("missing valid two-sided market mapping or book")
        direct = no["direct_mirror_top"]
        out[m["condition_id"]] = dict(
            yes_ask=next(iter(yes["asks"]), None),
            no_ask=next(iter(no["asks"]), None),
            yes_bid=next(iter(yes["bids"]), None),
            no_bid=next(iter(no["bids"]), None),
            canonical_book_at_ns=yes["book_updated_ns"],
            last_sized_direct_no=selected(
                direct,
                "ask",
                "bid",
                "received_ns",
                "matches_derived_top_and_sizes",
                "same_venue_time",
            ),
        )
    return out


def tape(legs):
    home = ROOT / "recorder"
    candidates = sorted((home / "segments").glob("*.jsonl.zst"))
    segments, prints = {}, []
    session = last_end = None
    for path, nxt in zip(candidates, candidates[1:]):
        if (
            int(nxt.name.split(".")[0]) <= START * NS
            or int(path.name.split(".")[0]) >= END * NS
        ):
            continue
        for kind, ns, _, data in entries(path):
            if kind == "header":
                if (
                    last_end is None
                    and ns > START * NS
                    or last_end is not None
                    and (ns != last_end or session != data["session"])
                ):
                    raise ValueError("discontinuous sealed coverage")
                session = data["session"]
                u = universe(home, data)
                ids = {
                    u.tokens[m[side + "_token"]]["i"]: (m["condition_id"], side)
                    for m in legs
                    for side in ["yes", "no"]
                }
            if kind == "frame" and START * NS <= ns < END * NS:
                for tag, idx, venue, *fields in data:
                    if tag == "t" and idx in ids:
                        cid, outcome = ids[idx]
                        prints.append(
                            dict(
                                cid=cid,
                                outcome=outcome,
                                side=fields[0],
                                price=fields[1],
                                shares=fields[2],
                                venue_ms=venue,
                                receive_ns=ns,
                            )
                        )
            if kind == "end":
                if data.get("reason") != "rotate":
                    raise ValueError("gap in trade window")
                last_end = data["confirmed_ns"]
        segments[path.name] = sha256(path.read_bytes()).hexdigest()
    if last_end is None or last_end < END * NS:
        raise ValueError("incomplete sealed coverage")
    return dict(
        segments_sha256=segments,
        start_s=START,
        end_exclusive_s=END,
        market_ws_trades=prints,
    )


def receipt():
    registry = next(
        e for e in json.loads(REGISTRY.read_bytes())["events"] if e["city"] == "NYC"
    )
    legs = registry["markets"]
    src, received = publications([], PRODUCT)
    last_cli = central_park()["current"]
    current = cf6(src["target"]["text_sha256"])
    previous = cf6(PREVIOUS_CF6)
    if (
        current["total_inches"] != last_cli["precip_inches"]
        or src["target"]["station"].casefold() != registry["station"].casefold()
    ):
        raise ValueError("bulletin amount or station disagreement")
    with closing(readonly(ROOT / "iem/evidence.sqlite")) as db:
        clm = [
            r["product_id"]
            for r in product_rows(SimpleNamespace(conn=db))
            if r["pil"] == "CLMNYC"
            and r["november"]
            and r["first_text_seen_utc"] < "2026-12-01T10:25:00.000Z"
        ]
    amount = Decimal(current["total_inches"])
    bounds = {}
    for m in legs:
        lo, hi = m["lower_inclusive"], m["upper_exclusive"]
        trigger = Decimal(hi) + Decimal("0.05") if hi is not None else None
        bounds[m["condition_id"]] = dict(
            label=m["group_item_title"],
            trigger_inches=str(trigger) if trigger else None,
            already_crossed_by_prior_cli=bool(
                trigger and Decimal(last_cli["precip_inches"]) >= trigger
            ),
            conditional_yes=(lo is None or amount >= Decimal(lo))
            and (hi is None or amount < Decimal(hi)),
        )
    marks = dict(
        protocol=1796120400 * NS, received=received, first_causal_grid=1796120580 * NS
    )
    wire = tape(legs)
    (trade,) = wire["market_ws_trades"]
    minute = trade["venue_ms"] // 60_000
    rewards = ROOT.parent / "rewards"
    packed = trades.slot_path(rewards, minute).read_bytes()
    slot = json.loads(zstandard.ZstdDecompressor().decompress(packed))
    cid = trade["cid"]
    if not (
        slot["complete"]
        and slot["minute"] == minute
        and slot["bracket_older_s"] < minute * 60
        and slot["bracket_latest_s"] >= (minute + 1) * 60
    ):
        raise ValueError("incomplete public trade minute")
    routing = trades.market_tokens(rewards, minute)
    leg = next(m for m in legs if m["condition_id"] == cid)
    public = dict(
        minute=minute,
        file_sha256=sha256(packed).hexdigest(),
        market_count=slot["counts"].get(cid, 0),
        routed_sides=[
            s for s in ("yes", "no") if routing.get(leg[s + "_token"]) == cid
        ],
        detailed_prints=[r for r in slot["rewarded_prints"] if r[1] == cid],
    )
    return dict(
        bulletin=src["target"],
        previous_and_first_received=src["polls"],
        cf6_current=current,
        cf6_previous=previous,
        prior_cli=selected(
            last_cli,
            "product_id",
            "issued_utc",
            "first_text_seen_utc",
            "text_sha256",
            "precip_inches",
        ),
        november_clm_at_cutoff=clm,
        contract_source=registry["source_url"],
        contract_publication=registry["publication_required"],
        buckets=bounds,
        gamma=gamma(legs),
        source_window=wire,
        public_trade_minute=public,
        snapshots={
            k: dict(receive_clock_ns=t, markets=books(legs, t))
            for k, t in marks.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, allow_nan=False))
