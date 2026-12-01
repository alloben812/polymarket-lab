"""Offline comparison of one fixed sealed WS segment with five C-12 taker-print receipts."""

from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json

from latency.dated_records.recorder import entries, Universe
from latency.rewards.capture import records
from latency.rewards.quoter_account import print_receipt
from latency.run import DATA


FIRST = 29934745  # 2026-12-01T00:25:00Z
STOP = FIRST + 5
SEGMENT = "01796084700011752000.jsonl.zst"
TIME_MS = 2000  # Absolute difference of venue millisecond and API second start.


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def scoped_tokens(path, scope, tick):
    # Rebuild the mapping for this exact minute. Reject conflicts and check the outcome label.
    claims = defaultdict(set)
    with records(path, skip_books=True) as rows:
        for row in rows:
            kind = row["type"]
            if kind not in ("multi", "gamma", "fallback"):
                continue
            for market in row["markets"]:
                if kind == "multi":
                    pairs = [(t["token_id"], t["outcome"]) for t in market["tokens"]]
                    cid = market["condition_id"]
                else:
                    pairs = zip(market["tokens"], market["outcomes"], strict=True)
                    cid = market["conditionId"]
                for token, label in pairs:
                    if token in scope:
                        claims[token].add((cid, label.casefold()))
    if row["type"] != "end" or row["minute"] != tick or not row["finished_ms"]:
        raise ValueError("unsealed C-12 metadata")
    same = {token for token, found in claims.items() if found == {scope[token][:2]}}
    return same, len(claims) - len(same)


def duplicates(rows, include_time):
    counts = Counter(
        tuple(
            row[k]
            for k in (["ms"] if include_time else [])
            + ["cid", "token", "side", "price", "size"]
        )
        for row in rows
    )
    return dict(
        repeated_keys=sum(n > 1 for n in counts.values()),
        surplus_rows=sum(n - 1 for n in counts.values()),
    )


def compare(ws, api):
    def sided(row):
        return (row["cid"], row["token"], row["side"], row["size"])

    near = {
        i: [
            j
            for j, b in enumerate(api)
            if sided(a) == sided(b) and abs(a["ms"] - b["ms"]) <= TIME_MS
        ]
        for i, a in enumerate(ws)
    }
    reverse = Counter(j for choices in near.values() for j in choices)
    pairs = [
        (i, choices[0])
        for i, choices in near.items()
        if len(choices) == 1 and reverse[choices[0]] == 1
    ]
    strict = [(i, j) for i, j in pairs if ws[i]["price"] == api[j]["price"]]
    differences = [(i, j) for i, j in pairs if ws[i]["price"] != api[j]["price"]]
    ambiguous_ws = sum(bool(candidates) for candidates in near.values()) - len(pairs)
    ambiguous_api = len(reverse) - len(pairs)

    def describe(pair):
        i, j = pair
        a, b = ws[i], api[j]
        return dict(
            cid=a["cid"],
            token=a["token"],
            side=a["side"],
            size=str(a["size"]),
            ws_price=str(a["price"]),
            api_price=str(b["price"]),
            ws_venue_ms=a["ms"],
            api_second=b["ms"] // 1000,
            api_minus_ws_ms=b["ms"] - a["ms"],
            ws_received_ns=a["recv_ns"],
        )

    examples = strict[:2]
    other_side = next(
        (
            pair
            for pair in strict
            if pair not in examples and ws[pair[0]]["side"] == "SELL"
        ),
        None,
    )
    if other_side is not None:
        examples.append(other_side)
    diff = [api[j]["ms"] - ws[i]["ms"] for i, j in pairs]
    return dict(
        ws_rows=len(ws),
        api_rows=len(api),
        same_token_side_size_time_unambiguous=len(pairs),
        exact_reported_price=len(strict),
        exact_price_abs_time_le_1000ms=sum(
            abs(api[j]["ms"] - ws[i]["ms"]) <= 1000 for i, j in strict
        ),
        exact_price_same_epoch_second=sum(
            api[j]["ms"] // 1000 == ws[i]["ms"] // 1000 for i, j in strict
        ),
        price_abs_nonzero_le_1e_minus_6=sum(
            abs(api[j]["price"] - ws[i]["price"]) <= Decimal("0.000001")
            for i, j in differences
        ),
        price_differences=[describe(pair) for pair in differences],
        distinct_exact_examples=[describe(pair) for pair in examples],
        time_offset_min_max_ms=[min(diff), max(diff)] if diff else None,
        no_time_side_size_counterpart_ws=sum(not choices for choices in near.values()),
        no_time_side_size_counterpart_api=sum(
            j not in reverse for j in range(len(api))
        ),
        ambiguous_ws=ambiguous_ws,
        ambiguous_api=ambiguous_api,
        duplicate_reported_signatures_with_time={
            k: duplicates(r, True) for k, r in (("ws", ws), ("api", api))
        },
        duplicate_reported_signatures_ignoring_time={
            k: duplicates(r, False) for k, r in (("ws", ws), ("api", api))
        },
    )


def run():
    segment = DATA / "dated-records/recorder/segments" / SEGMENT
    rewards = DATA / "rewards"
    ws, api = [], []
    for kind, wall, _, payload in entries(segment):
        if kind == "header":
            u = Universe(payload["markets"])
            if u.digest != payload["market_sha256"]:
                raise ValueError("bad WS universe")
            scope = {
                token: (m["condition_id"], label.casefold(), m["family"])
                for m in u.markets
                for token, label in zip(m["tokens"], m["outcomes"], strict=True)
            }
            header = wall
        elif kind == "end":
            if payload["reason"] != "rotate":
                raise ValueError("discontinuous WS segment")
            footer = wall
            confirmed = payload["confirmed_ns"]
        elif kind == "frame":
            for e in payload:
                if e[0] == "t":
                    token = u.ids[e[1]]
                    ws.append(
                        dict(
                            cid=scope[token][0],
                            token=token,
                            side=e[3],
                            price=Decimal(e[4]),
                            size=Decimal(e[5]),
                            ms=e[2],
                            recv_ns=wall,
                        )
                    )
    cids = {a[0] for a in scope.values()}
    families = {a[0]: a[2] for a in scope.values()}
    mins = []
    detail = []
    counts = Counter()
    known = {}
    for tick in range(FIRST, STOP):
        meta = rewards / "minutes" / f"{tick}.jsonl.zst"
        tape = rewards / "trades" / f"{tick}.json.zst"
        doc = print_receipt(rewards, tick)
        if (
            not doc
            or doc["bracket_latest_s"] < (tick + 1) * 60
            or doc["bracket_older_s"] >= tick * 60
        ):
            raise ValueError("API minute lacks both boundary witnesses")
        ids, conflicts = scoped_tokens(meta, scope, tick)
        known[tick] = ids
        rows = doc["rewarded_prints"]
        if not all(ts // 60 == tick for ts, *_ in rows):
            raise ValueError("API timestamp outside receipt")
        printed = Counter()
        for ts, cid, token, side, px, size in rows:
            if token in ids and scope[token][0] == cid:
                api.append(
                    dict(
                        cid=cid,
                        token=token,
                        side=side,
                        price=Decimal(str(px)),
                        size=Decimal(str(size)),
                        ms=ts * 1000,
                    )
                )
                printed[cid] += 1
        tally = {cid: n for cid, n in doc["counts"].items() if cid in cids}
        counts.update({(tick, cid): n for cid, n in tally.items()})
        ws_min = [r for r in ws if r["ms"] // 60000 == tick]
        detail.extend(r for r in ws_min if r["token"] in ids)
        mins.append(
            dict(
                minute=tick,
                api_sha256=digest(tape),
                metadata_sha256=digest(meta),
                recorded_api_tokens=len(ids),
                conflicting_token_mappings=conflicts,
                api_pairs=sum(set(m["tokens"]) <= ids for m in u.markets),
                ws_all=len(ws_min),
                ws_in_api_map=sum(r["token"] in ids for r in ws_min),
                api_cid_counts=sum(tally.values()),
                api_detailed=sum(printed.values()),
                unbound_api_detail_rows=sum(
                    (cid in cids or tok in scope)
                    and (tok not in ids or scope[tok][0] != cid)
                    for _, cid, tok, *_ in rows
                ),
                api_global_rows_without_resolved_cid=doc["unresolved_other_rows"],
                oldest_witness_s=doc["bracket_older_s"],
                latest_witness_s=doc["bracket_latest_s"],
                sealed_at_ms=doc["sealed_at_ms"],
            )
        )
    ws_counts = Counter(
        (r["ms"] // 60000, r["cid"]) for r in ws if FIRST <= r["ms"] // 60000 < STOP
    )
    keys = set(ws_counts) | set(counts)
    fam = {}
    for family in sorted(set(families.values())):
        k = [(t, c) for t, c in keys if families[c] == family]
        w = [r for r in detail if families[r["cid"]] == family]
        a = [r for r in api if families[r["cid"]] == family]
        common = [
            {scope[token][0] for token in ids if scope[token][2] == family}
            for ids in known.values()
        ]
        result = compare(w, a)
        fam[family] = dict(
            dated_markets=sum(m["family"] == family for m in u.markets),
            common_markets_min=min(map(len, common)),
            common_markets_max=max(map(len, common)),
            ws_all=sum(ws_counts[x] for x in k),
            api_cid_counts=sum(counts[x] for x in k),
            ws_detailed=len(w),
            api_detailed=len(a),
            strict_pairs=result["exact_reported_price"],
            differing_price_pairs=len(result["price_differences"]),
        )
    return dict(
        command="latency/.venv/bin/python -m latency.dated_records.recorder_trade_overlap",
        window_utc="[2026-12-01 00:25:00, 2026-12-01 00:30:00)",
        segment=SEGMENT,
        segment_sha256=digest(segment),
        method="WS last_trade_price versus C-12 /v2/trades?taker_only=true. Pairs require the same condition, reported token/outcome, BUY/SELL and share quantity. Each row must have exactly one candidate in both directions within ±2000 ms of the reported API second start. The price check uses the exact decimal representations in the sealed sources. WS timestamps have milliseconds. API timestamps have whole seconds. Each collector records local receipt separately.",
        caveat="These sources expose no common execution ID. A pair is a correspondence of observed fields. API boundary witnesses apply to that public feed. Detailed API rows are available for the subset mapped that minute. Each zero is a count in these observations.",
        source_coverage=dict(
            header_ns=header,
            confirmed_through_ns=confirmed,
            footer_ns=footer,
            ws_venue_outside=sum(not FIRST <= r["ms"] // 60000 < STOP for r in ws),
            ws_receive_outside=sum(
                not FIRST <= r["recv_ns"] // 60000000000 < STOP for r in ws
            ),
            venue_vs_receive_minute_crossings=sum(
                r["ms"] // 60000 != r["recv_ns"] // 60000000000 for r in ws
            ),
            ws_in_outer_2s=sum(
                min(r["ms"] - FIRST * 60000, STOP * 60000 - r["ms"]) <= TIME_MS
                for r in ws
            ),
            api_detailed_in_outer_2s=sum(
                min(r["ms"] - FIRST * 60000, STOP * 60000 - r["ms"]) <= TIME_MS
                for r in api
            ),
        ),
        minutes=mins,
        families=fam,
        cid_counts=dict(
            ws=sum(ws_counts.values()),
            api=sum(counts.values()),
            positive_market_minutes=len(keys),
            distinct_cids=len({cid for _, cid in keys}),
            ws_without_api_token_detail=sum(ws_counts.values()) - len(detail),
            api_counts_without_token_detail=sum(counts.values()) - len(api),
        ),
        aggregate_disagreements=[
            dict(minute=t, cid=c, ws=ws_counts[(t, c)], api=counts[(t, c)])
            for t, c in sorted(keys)
            if ws_counts[(t, c)] != counts[(t, c)]
        ],
        overlap=compare(detail, api),
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
