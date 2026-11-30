import gzip
import json
from hashlib import sha256
import pytest
from latency.lead3_archive import semantic as s


def make(
    slug,
    *,
    tags=("crypto", "weekly", "neg-risk", "multi-strikes", "hit-price"),
    out=("Yes", "No"),
):
    e = dict(
        tags=[dict(slug=t) for t in tags],
        slug="price-on-august-18",
        seriesSlug="ethereum-neg-risk-weekly",
        startTime="2026-08-17T16:00:00Z",
    )
    m = dict(
        slug=slug,
        endDate="2026-08-18T16:00:00Z",
        outcomes=json.dumps(out),
        clobTokenIds='["101","102"]',
        conditionId="0x" + "1" * 64,
        closed=True,
        closedTime="2026-08-18T16:01:00Z",
        outcomePrices='["0","1"]',
        feeSchedule={"rate": 0.075},
    )
    return e, m


@pytest.mark.parametrize(
    "slug,kind",
    [
        ("xrp-above-1pt25-on-august-18-2026", "above"),
        (
            "will-the-price-of-bitcoin-be-between-64000-66000-on-august-18-2026",
            "between",
        ),
        (
            "will-the-price-of-xrp-be-greater-than-1pt50-on-august-18-2026",
            "between-tail",
        ),
        ("will-the-price-of-xrp-be-less-than-0pt80-on-august-18-2026", "between-tail"),
        ("will-xrp-dip-to-0pt6-on-august-17", "dip"),
        ("will-bitcoin-reach-64k-on-august-18", "reach"),
    ],
)
def test_semantic_date_overrides_weekly_listing_and_preserves_fixed_fee(slug, kind):
    r = s.convert(*make(slug))
    assert (
        r["semantic_class"] == kind
        and r["fixed_rate"] == "0.01"
        and r["actual_fee"] == 0.075
    )


@pytest.mark.parametrize(
    "slug",
    [
        "bitcoin-above-66000-on-august-18-2026-8pm-et",
        "will-bitcoin-reach-64k-in-august",
        "bitcoin-above-65000-this-week",
        "btc-updown-5m-123",
    ],
)
def test_intraday_week_and_month_questions_excluded(slug):
    assert s.convert(*make(slug)) is None
    assert (
        s.convert(
            *make("bitcoin-above-66k-on-august-18", tags=("stocks", "multi-strikes"))
        )
        is None
    )


def test_24hour_crypto_updown_keeps_asset_and_exact_window():
    e, m = make("bitcoin-cash-up-or-down-on-august-18", out=("Up", "Down"))
    assert s.convert(e, m)["asset"] == "BCH"
    e["startTime"] = "2026-08-18T15:00:00Z"
    assert s.convert(e, m) is None


def test_fourth_observed_loss_and_bbo_gate_are_separate(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    from latency.lead3_archive import semantic_replay as replay

    monkeypatch.setattr(replay, "OUT", tmp_path)
    folder = tmp_path / "days"
    folder.mkdir()
    items = []
    for i in range(5):
        cid = "0x" + str(i) * 64
        m = dict(
            condition_id=cid,
            semantic_class="above",
            slug="market-" + str(i),
            close_ms=100,
            outcomes=["Yes", "No"],
            tokens=["11", "12"],
        )
        row = dict(
            t_d=10 + i,
            token="11",
            bbo_match=i % 2 == 0,
            won=False,
            status="filled",
            ask_at_trigger=".95",
        )
        items.append(
            dict(
                market=m,
                canonical="11",
                grids=[
                    dict(
                        rows=[row],
                        bbo={"matched" if row["bbo_match"] else "mismatch": 1},
                    )
                ],
            )
        )
    p = folder / "d.gz"
    with gzip.open(p, "wt") as f:
        for item in items:
            f.write(json.dumps(item) + "\n")
    d = dict(
        file=p.name,
        day="2026-08-18",
        sha256=sha256(p.read_bytes()).hexdigest(),
        classes={"above": 5},
        excluded=[],
        missing_hours={},
        missing_canonical=[],
    )
    r = replay.aggregate([d])
    assert r["observed_fourth_loss"]["t_d"] == 13 and r["observed_loss_count"] == 5
    assert r["prefix_bbo"] == {"matched": 2, "mismatch": 2} and not r["bbo_meets_97pct"]
    assert r["independent_data_gate"] == "not_established"


def test_proven_empty_row_group_can_flow_through_arrow_20_indices():
    pa = pytest.importorskip("pyarrow")
    from latency.lead3_archive import semantic_replay as replay
    from pyarrow import compute as pc
    from types import SimpleNamespace

    class Remote:
        meta = SimpleNamespace(num_row_groups=1)

        def limits(self, i):
            return {
                "market": SimpleNamespace(
                    has_min_max=True, min=bytes(32), max=bytes(32)
                )
            }

        def group(self, *args):
            pytest.fail("should not download an irrelevant group")

    v = replay.View(Remote(), {b"x" * 32})
    cols = v.read_row_group(0, ["market", "event_type"])
    mask = pc.and_(
        pc.is_in(cols["market"], value_set=pa.array([b"x" * 32])),
        pc.is_in(cols["event_type"], value_set=pa.array(["book"])),
    )
    assert isinstance(mask, pa.Array) and not len(pc.indices_nonzero(mask))
