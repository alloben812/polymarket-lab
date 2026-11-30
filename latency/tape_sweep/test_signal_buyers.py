import gzip
from hashlib import sha256
import json

import pytest

from latency.tape_sweep import causal, fetch, signal_buyers as report


def e(i=0, t=100, side=0, P10=0.7, res=1, conf=True):
    return dict(i=i, t0=t, side=side, P10=P10, res=res, conf=conf, rate=0.05)


def test_all_buys_both_directions_and_fees_without_confirmation():
    # Anchor row is the second print at this second. The first one must not leak in.
    rows = [
        [100, 1, 0, 0.4, 1000],
        [100, 1, 0, 0.8, 2],
        [100, 0, 1, 0.3, 3],
        [100, 0, 0, 0.1, 9],
        [101, 1, 0, 0.7, 5],
        [101, 1, 1, 0.4, 1],
        [102, 1, 0, 0.5, 1],
        [104, 0, 1, 0.6, 1],
        [105, 1, 0, 0.3, 1],
        [110, 0, 1, 0.3, 1],
        [130, 1, 0, 0.2, 1],
        [220, 0, 1, 0.6, 1],
        [700, 1, 0, 0.9, 1],
        [701, 1, 0, 0.4, 18],
    ]
    g = report.family_metrics()
    report.market_metrics(g, [e(i=1, P10=0.6, conf=False)], rows)
    out = report.family_output(g, 2)
    assert [r["all"]["prints"] for r in out] == [2, 1, 2, 1, 1, 1, 2]
    a = out[0]["all"]
    # A high-priced losing buy and purchase via selling the complementary token are both counted.
    cost = 0.8 * 2 + 0.7 * 3
    fees = 0.05 * (0.8 * 0.2 * 2 + 0.7 * 0.3 * 3)
    assert a["turnover_usd"] == pytest.approx(cost)
    assert a["price_600s"]["net_usd"] == pytest.approx(5 * 0.6 - cost - fees)
    assert a["resolution"]["net_usd"] == pytest.approx(5 - cost - fees)
    assert out[0]["strata"]["not_held"]["prints"] == 2
    assert a["price_600s"]["scaled_family_net_per_week"] == pytest.approx(
        a["price_600s"]["net_usd"] * 2 / report.WEEKS
    )


def test_missing_price_and_negative_complement_and_boundary():
    rows = [[100, 1, 1, 0.4, 4], [700, 0, 0, 0.3, 3], [701, 1, 0, 0.9, 2]]
    g = report.family_metrics()
    d = report.market_metrics(
        g,
        [
            e(side=1, P10=None, res=1, conf=False),
            e(i=1, t=700, side=1, P10=0.8, res=None, conf=False),
        ],
        rows,
    )
    assert d == 1
    out = report.family_output(g, None)
    a = out[0]["all"]
    assert (
        a["prints"] == 2
        and a["price_600s"]["unknown_price_prints"] == 1
        and a["resolution"]["unknown_price_prints"] == 1
    )
    assert out[0]["strata"]["no_price_600s"]["price_600s"]["net_usd"] is None
    assert out[0]["strata"]["no_price_600s"]["resolution"]["net_usd"] == pytest.approx(
        -1.6 - 0.05 * 0.4 * 0.6 * 4
    )
    assert out[0]["strata"]["not_held"]["price_600s"]["net_usd"] == pytest.approx(
        3 * (0.2 - 0.7) - 0.05 * 0.7 * 0.3 * 3
    )
    assert out[1]["all"]["resolution"]["net_usd"] == 0


def test_sanitised_selector_matches_frozen_with_equal_second_anchor(tmp_path):
    p = tmp_path / "s3_events.py"
    p.write_bytes(fetch.blob(p.name))
    m = dict(
        cid="m", fam="economics", rank=1, part="late", op=[1, 0], slug="s", event="g"
    )
    data = [[t, 1, 0, 0.4, 5] for t in [120, 190, 230, 260, 335, 375]]
    data.extend(
        [
            [400, 1, 0, 0.401, 5],
            [400, 1, 0, 0.44, 5],
            [405, 1, 0, 0.54, 5],
            [945, 1, 0, 0.50, 5],
            [950, 1, 0, 0.52, 5],
            [1040, 1, 0, 0.55, 5],
        ]
    )
    with report.selector(p) as sel:
        clean = sel(m, data, False)
    with causal.estimator(p) as frozen:
        old = frozen.market_events(m, [r + ["synthetic"] for r in data], False)
    assert len(clean) == len(old) == 1
    exact = clean[0]
    assert exact["i"] == 7 and exact["anchor_price0"] == 0.44 and exact["side"] == 0
    for field in ("t0", "P10", "res", "L", "conf", "rate", "ld"):
        assert exact[field] == old[0][field]
    assert set(exact) == {
        "cid",
        "fam",
        "part",
        "rank",
        "event",
        "t0",
        "i",
        "side",
        "L",
        "J",
        "P10",
        "res",
        "conf",
        "rate",
        "ld",
        "anchor_price0",
    }


def test_published_report_cross_checks():
    root = fetch.HERE
    raw = (root / "signal_buyers.json").read_bytes()
    doc = json.loads(raw)
    report.validate(doc)
    assert sha256(raw).hexdigest() in (root / "signal_buyers.md").read_text()
    assert (
        len(doc["families"]),
        len(doc["total"]),
        doc["source_receipt"]["events"],
        doc["source_receipt"]["rows"],
    ) == (82, 7, 2889, 14079901)
    assert sum(b["all"]["prints"] for b in doc["total"]) > 0
    assert not any(b"wallet" in line for line in raw.splitlines())
    f = report.STAGE / "events.jsonl.gz"
    if f.exists():
        assert sha256(f.read_bytes()).hexdigest() == doc["source_receipt"]["sha256"]
        with gzip.open(f, "rt") as stream:
            assert sum(1 for _ in stream) == 2889


def test_local_two_families_independent_cash_ledger():
    from collections import defaultdict
    import math
    from latency.tape_sweep import full_store

    if (
        not (fetch.DATA / "full.sqlite").exists()
        or not (report.STAGE / "events.jsonl.gz").exists()
    ):
        pytest.skip("local sealed tapes are required")
    selected = {"soccer-top-ml", "crypto-updown-15m-btc"}
    with gzip.open(report.STAGE / "events.jsonl.gz", "rt") as stream:
        anchors = defaultdict(list)
        for line in stream:
            a = json.loads(line)
            if a["fam"] in selected:
                anchors[a["cid"]].append(a)
    # Value shares at each independent endpoint and subtract total cash debits afterwards.
    # Boundaries are explicit, with no call to the implementation's bucketing or price conversion.
    funds = defaultdict(list)
    with full_store.open_readonly() as db:
        for cid, group in anchors.items():
            rows = [r[:5] for page in full_store.market_pages(db, cid) for r in page]
            rows.reverse()
            rows.sort(key=lambda r: r[0])
            for a in group:
                assert rows[a["i"]][0] == a["t0"]
                for t, buy, oi, p, z in rows[a["i"] :]:
                    dt = t - a["t0"]
                    if dt > 600:
                        break
                    same = oi == a["side"]
                    if same != bool(buy):
                        continue
                    price = p if same else 1 - p
                    cash = z * price
                    fee = z * a["rate"] * price * (1 - price)
                    bucket = next(
                        i
                        for i, bound in enumerate([1, 2, 5, 10, 30, 120, 601])
                        if dt < bound
                    )
                    for mark in ["P10", "res"]:
                        val = a[mark]
                        if val is None:
                            continue
                        funds[a["fam"], bucket, mark].append(
                            ((val if a["side"] == 0 else 1 - val) * z, cash, fee)
                        )
    published = json.loads((fetch.HERE / "signal_buyers.json").read_bytes())["families"]
    for f in selected:
        for i, cell in enumerate(published[f]["buckets"]):
            for mark, key in [("P10", "price_600s"), ("res", "resolution")]:
                val = cell["all"][key]
                triples = funds[f, i, mark]
                assert val["purchase_prints_valued"] == len(triples)
                accrual, cash, fee = [
                    math.fsum(x[j] for x in triples) for j in range(3)
                ]
                assert val["valued_turnover_usd"] == pytest.approx(cash, abs=0.00001)
                assert val["valued_fees_usd"] == pytest.approx(fee, abs=0.00001)
                assert (val["net_usd"] or 0) == pytest.approx(
                    accrual - cash - fee, abs=0.00001
                )
