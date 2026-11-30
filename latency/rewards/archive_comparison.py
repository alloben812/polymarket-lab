"""Compare five overlapping snapshot minutes plus the first local /multi capture. Offline only."""

from collections import Counter
from datetime import datetime, UTC
from hashlib import sha256
import json
import subprocess

from decimal import Decimal
from math import floor, ceil
from latency.rewards.protocol_report import snapshot, iso
from latency.rewards.formula import evaluate, levels, SCALE, maker_score
from latency.rewards.capture import ROOT, records
import zstandard

ARCHIVE = "2e3a3bc"
D = ROOT
FIRST_OVERLAP = 29934529
FIRST_MULTI = 29934536


def half(yes, size, band):
    b, a = levels(yes, "bids"), levels(yes, "asks")
    bb, ba = max(b), min(a)
    bids = [p for p, z in b.items() if z >= size]
    asks = [p for p, z in a.items() if z >= size]
    if not bids or not asks:
        return None
    abb, aba = max(bids), min(asks)
    tick = int(round(float(yes["tick_size"]) * SCALE))
    mid = (abb + aba) / 2
    v = float(band) * SCALE / 100
    qb = floor((mid - v / 2) / tick + 1e-9) * tick
    qa = ceil((mid + v / 2) / tick - 1e-9) * tick
    if qb >= ba or qa <= bb or qb < tick or qa > SCALE - tick:
        return None
    mid = (max(abb, qb) + min(aba, qa)) / 2
    if not 0 <= mid - qb < v or not 0 <= qa - mid < v:
        return None
    z1 = sum(
        z * (1 - (mid - p) / v) ** 2
        for p, z in b.items()
        if z >= size and 0 <= mid - p < v
    )
    z2 = sum(
        z * (1 - (p - mid) / v) ** 2
        for p, z in a.items()
        if z >= size and 0 <= p - mid < v
    )
    central = 0.1 * SCALE <= mid <= 0.9 * SCALE
    other = min(z1, z2) + (abs(z1 - z2) / 3 if central else 0)
    own = maker_score(
        size * (1 - (mid - qb) / v) ** 2, size * (1 - (qa - mid) / v) ** 2, central
    )
    return (own, other, qb / SCALE, qa / SCALE)


def ms(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%H:%M:%S.%f")[:-3]


def measure(tick, reference):
    p = D / "minutes" / f"{tick}.jsonl.zst"
    q = D / "trades" / f"{tick}.json.zst"
    c, meta, books, recv, end = snapshot(p, tick)
    times = {}
    rows = {}
    with records(p) as rs:
        for row in rs:
            if row["type"] in ["current", "multi", "books"]:
                times.setdefault(row["type"], [row["sent_ms"], row["received_ms"]])[
                    -1
                ] = row["received_ms"]
            if row["type"] == "multi":
                rows.update({m["condition_id"]: m for m in row["markets"]})
    reward = {cid for cid, cfg in c.items() if float(cfg["total_daily_rate"]) >= 20}
    multi_rate = None
    if rows:
        from latency.rewards.protocol_report import multi_rate as mr

        multi_rate = sum(mr(r, tick) >= 20 for r in rows.values())
    counts = Counter()
    example = None
    for cid in reward:
        m = meta.get(cid, {})
        if (
            m.get("closed")
            or m.get("acceptingOrders") is False
            or m.get("enableOrderBook") is False
        ):
            counts["closed"] += 1
            continue
        toks = m.get("tokens", [])
        if [x.casefold() for x in m.get("outcomes", [])] == ["no", "yes"]:
            toks = list(reversed(toks))
        if len(toks) != 2 or any(k not in books.get(cid, {}) for k in toks):
            counts["no_pair"] += 1
            continue
        y, n = [books[cid][k] for k in toks]
        size = float(c[cid]["rewards_min_size"])
        band = float(c[cid]["rewards_max_spread"])
        try:
            v = evaluate(y, n, size, band)
        except (ValueError, KeyError):
            counts["invalid"] += 1
            continue
        if v["capital"] > 200:
            counts["over_budget"] += 1
            continue
        counts["examined"] += 1
        h = half(y, size, band)
        pos = h is not None and h[0] > 0
        hz = pos and h[1] == 0
        counts["half_admissible"] += pos
        counts["half_zero_other"] += hz
        if v["competitor"] == 0:
            counts["zero_comp"] += 1
            counts["zero_own_zero"] += v["share"] == 0
            counts["zero_own_positive"] += v["share"] > 0
            counts["zero_k0_half_positive"] += pos
            if (
                m.get("slug") == "will-donk-be-the-pgl-major-singapore-2026-mvp"
                and hz
                and v["share"] == 0
            ):
                example = dict(
                    slug=m.get("slug"),
                    b=max(levels(y, "bids")) / SCALE,
                    a=min(levels(y, "asks")) / SCALE,
                    band=band,
                    minsize=size,
                    half_bid=h[2],
                    half_ask=h[3],
                    rate=c[cid]["total_daily_rate"],
                )
    raw = json.loads(zstandard.ZstdDecompressor().decompress(q.read_bytes()))
    assert raw["complete"]
    sample = [r for r in raw["rewarded_prints"] if r[1] in reward]
    off = sum(Decimal(str(r[4])) * 100 % 1 != 0 for r in sample)
    extra = sum(int(v) for cid, v in raw["counts"].items() if cid in reward) - len(
        sample
    )
    pairs = {}
    if tick == FIRST_MULTI:
        for idx, title, _, _ in reference["account"]["report_P"]["per_market"]:
            matched = [
                cid
                for cid, m in meta.items()
                if cid in c and (m.get("question") or "").casefold() == title.casefold()
            ]
            if len(matched) == 1:
                cid = matched[0]
                pairs[str(idx)] = dict(
                    title=title,
                    slug=meta[cid].get("slug"),
                    live_rate=c[cid]["total_daily_rate"],
                    archive_rates=sorted(
                        set(
                            row[5]
                            for row in reference["account_vs_universe_report_P"]
                            if row[0] == idx
                        )
                    ),
                )
    return dict(
        minute=iso(tick),
        times={k: list(map(ms, t)) for k, t in times.items()},
        eligible=len(reward),
        multi_at_least_20=multi_rate,
        valid=dict(counts),
        sample_prints=len(sample),
        offcent=off,
        counts_without_print=extra,
        example=example,
        title_matches=pairs,
        input_sha256=[
            sha256(p.read_bytes()).hexdigest(),
            sha256(q.read_bytes()).hexdigest(),
        ],
    )


def main():
    reference = json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                ARCHIVE + ":studies/gaps/rewards_yield_map/audit/reagg.json",
            ],
            cwd=ROOT.parents[2],
        )
    )
    results = [
        measure(t, reference)
        for t in [*range(FIRST_OVERLAP, FIRST_OVERLAP + 5), FIRST_MULTI]
    ]
    print(
        json.dumps(
            results, ensure_ascii=False, sort_keys=True, indent=1, allow_nan=False
        )
    )


if __name__ == "__main__":
    main()
