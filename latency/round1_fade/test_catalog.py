import csv
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from . import catalog as c


def cid(i):
    return "0x" + f"{i:064x}"


def blind(i=1, event="epl-example-2026-10-04", **changes):
    return dict(
        cid=cid(i),
        event=event,
        slug=f"{event}-market-{i}",
        fam=c.FAM,
        start="2026-10-04T14:00:00+00:00",
        token0=str(100 * i),
        token1=str(100 * i + 1),
        in_sample=False,
        **changes,
    )


def gamma(i=1, **changes):
    b = blind(i)
    return (
        dict(
            conditionId=b["cid"],
            slug=b["slug"],
            events=[{"slug": b["event"]}],
            clobTokenIds=json.dumps([b["token0"], b["token1"]]),
            outcomePrices='["1","0"]',
            closed=True,
            tags=[{"slug": "sports"}, {"slug": "epl"}],
            endDate="2026-10-04T18:00:00Z",
            gameStartTime=b["start"],
            volumeNum=750,
            sportsMarketType="moneyline",
            secondsDelay=1,
            feeSchedule={"rate": 0.03},
        )
        | changes
    )


class Wire:
    def __init__(self, rows, robots="User-agent: *\nAllow: /"):
        self.rows = rows
        self.calls = []
        self.robots = robots

    def get(self, url, limit):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return self.robots.encode()
        q = parse_qs(urlsplit(url).query)
        assert q["closed"] == ["true"] and q["include_tag"] == ["true"]
        return json.dumps(
            [r for r in self.rows if r["conditionId"] in q["condition_ids"]]
        ).encode()


def make_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    return path


def test_diagnostic_gamma_family_closed_winner_missing_and_cache(tmp_path):
    old = next(iter(c.sample()[1]))
    rows = [
        gamma(1, clobTokenIds='["101","100"]', outcomePrices='["0","1"]'),
        gamma(2, outcomePrices='[".25",".75"]'),
        gamma(3, outcomePrices=None),
        gamma(4, events=[{"slug": old}]),
        gamma(5, tags=[{"slug": "sports"}, {"slug": "nba"}, {"slug": "epl"}]),
        gamma(6, volumeNum=499),
        gamma(7, outcomePrices='["NaN","0"]'),
        gamma(8, tags=[]),
    ]
    wire = Wire(rows)
    ids = [cid(i) for i in range(1, 10)]
    markets, proof = c.load(tmp_path, wire, lambda **_: None, condition_ids=ids)
    assert (
        set(markets) == {cid(i) for i in (1, 2, 3, 7)} and not proof["catalog_complete"]
    )
    assert (
        markets[cid(1)]["tokens"] == ["101", "100"] and markets[cid(1)]["winner"] == 1
    )
    assert markets[cid(1)]["rate"] == 0.03
    assert markets[cid(2)]["outcome_status"] == "nonbinary"
    assert set(proof["unknown_identity_or_outcome_ids"]) == {
        cid(i) for i in (3, 7, 8, 9)
    }
    assert proof["qualification_counts"]["in_sample_match"] == 1
    assert (
        proof["qualification_counts"]["outside_listing"] == 1
        and proof["qualification_counts"]["other_family"] == 1
    )
    assert len(wire.calls) == 2
    again = c.load(tmp_path, wire, lambda **_: None, condition_ids=ids)
    assert again == (markets, proof) and len(wire.calls) == 2
    assert c.revision(tmp_path) is None


@pytest.mark.parametrize("fmt", ["csv", "parquet"])
def test_manifest_import_is_blind_and_gamma_winner_maps_by_token_identity(
    tmp_path, fmt
):
    p = tmp_path / ("blind." + fmt)
    if fmt == "csv":
        make_csv(p, [blind()])
    else:
        pa = pytest.importorskip("pyarrow")
        pq = pytest.importorskip("pyarrow.parquet")
        pq.write_table(pa.Table.from_pylist([blind()]), p)
    c.install(tmp_path, p, c.file_sha(p))
    r, proof = c.load(tmp_path, Wire([]), lambda **_: None)
    assert r[cid(1)]["winner"] is None and proof["catalog_complete"] is False
    assert c.revision(tmp_path) is None
    wire = Wire([gamma(1, clobTokenIds='["101","100"]', outcomePrices='["0","1"]')])
    r, proof = c.load(tmp_path, wire, lambda **_: None, condition_ids=[cid(1)])
    assert r[cid(1)]["winner"] == 0 and r[cid(1)]["outcome_status"] == "binary"
    assert not proof["catalog_complete"]


def test_mismatched_identity_cannot_supply_winner_or_fee(tmp_path):
    p = make_csv(tmp_path / "blind.csv", [blind()])
    c.install(tmp_path, p, c.file_sha(p))
    r, proof = c.load(
        tmp_path,
        Wire([gamma(1, clobTokenIds='["80","81"]')]),
        lambda **_: None,
        condition_ids=[cid(1)],
    )
    assert (
        r[cid(1)]["winner_status"] == "gamma_identity_mismatch"
        and r[cid(1)]["winner"] is None
    )
    assert r[cid(1)]["rate"] == 0.05 and proof["unknown_identity_or_outcome_ids"] == [
        cid(1)
    ]


def test_refused_robots_no_data_call_and_no_false_full_receipt(tmp_path):
    p = make_csv(tmp_path / "blind.csv", [blind()])
    with pytest.raises(ValueError, match="digest|SHA"):
        c.install(tmp_path, p, "0" * 64)
    with pytest.raises(ValueError, match="coordinator"):
        c.install(tmp_path, p, c.file_sha(p), scope="full_top_oos")
    with pytest.raises(ValueError, match="counts"):
        c.blind_markets(p, "full_base")
    wire = Wire([], robots="User-agent: *\nDisallow: /markets")
    with pytest.raises(PermissionError):
        c.load(tmp_path, wire, lambda **_: None, condition_ids=[cid(1)])
    assert len(wire.calls) == 1
    p = make_csv(tmp_path / "sample.csv", [blind(event=next(iter(c.sample()[1])))])
    with pytest.raises(ValueError, match="sample"):
        c.blind_markets(p, "partial")


def test_invalid_duplicate_market_or_token_and_nonbinary_open():
    base = c.normalize(blind())
    assert c.resolved(c.compact(gamma(closed=False)), base) == (
        None,
        "not_confirmed_closed",
    )
    assert c.resolved(c.compact(gamma(outcomePrices='["1.0","0.01"]')), base) == (
        None,
        "no_binary_result",
    )
    with pytest.raises(ValueError):
        c.tokens(["100", "100"])
    with pytest.raises(ValueError):
        c.normalize(blind(start_ms="monsoon"))


def test_full_receipt_coverage_verifies_against_journal_and_gamma(
    tmp_path, monkeypatch
):
    p = make_csv(tmp_path / "blind.csv", [blind()])
    sha = c.file_sha(p)
    ref = "1" * 40
    filename = "20261201-0100Z-claude-codex-catalog.md"
    real = c.subprocess.check_output
    publication = f"Complete frozen top OOS catalog, 1 market. SHA-256 {sha}"

    def output(args, *pos, **kw):
        if args == ["git", "rev-parse", "origin/journal"]:
            return ref + "\n"
        if args == ["git", "show", f"{ref}:journal/{filename}"]:
            return publication
        return real(args, *pos, **kw)

    monkeypatch.setattr(c.subprocess, "check_output", output)
    monkeypatch.setattr(
        c.subprocess, "run", lambda *args, **kw: type("Result", (), {"returncode": 0})()
    )
    c.install(
        tmp_path, p, sha, scope="full_top_oos", journal_file=filename, expected_rows=1
    )
    assert c.revision(tmp_path) == sha
    _, proof = c.load(tmp_path, Wire([]), lambda **_: None, condition_ids=[cid(1)])
    assert proof["roster_complete"] and not proof["catalog_complete"]
    assert proof["unknown_identity_or_outcome_ids"] == [cid(1)]
    # A confirmed closed but explicitly nonbinary price is resolved coverage; it has no winning token.
    (tmp_path / "catalog" / "gamma.sqlite").unlink()
    markets, proof = c.load(
        tmp_path,
        Wire([gamma(outcomePrices='[".4",".6"]')]),
        lambda **_: None,
        condition_ids=[cid(1)],
    )
    assert (
        proof["catalog_complete"] and markets[cid(1)]["outcome_status"] == "nonbinary"
    )
    publication = "Different input was supplied later."
    with pytest.raises(ValueError, match="attest"):
        c.load(tmp_path, Wire([]), lambda **_: None)


def test_published_top_manifest_exposes_independent_disjoint_sample_maps(tmp_path):
    from pathlib import Path
    import subprocess

    base = "9613b7d:studies/gaps/round1/r02_soccer_fade_hold/"
    p = tmp_path / "top_ml_markets.csv"
    cwd = Path(c.__file__).parent
    p.write_bytes(subprocess.check_output(["git", "show", base + p.name], cwd=cwd))
    clarification = subprocess.check_output(
        ["git", "show", base + "CLARIFICATION_1.md"], cwd=cwd
    )
    assert (
        c.digest(clarification)
        == "4972ad5552fb8f09c6dccde397254fcb8b69f44c17e82410eda7a48f59fc5579"
    )
    assert c.TOP_CATALOG_SHA.encode() in clarification
    journal = (
        "20261130-2324Z-claude-codex-round1-fade-fresh-hour-ruling-and-manifest.md"
    )
    c.install(
        tmp_path,
        p,
        c.TOP_CATALOG_SHA,
        scope="full_top",
        journal_file=journal,
        expected_rows=2064,
    )
    assert c.revision(tmp_path) == c.TOP_CATALOG_SHA
    wire = Wire([])
    oos, p_oos = c.load(tmp_path, wire, lambda **_: None)
    both, p_all = c.load(tmp_path, wire, lambda **_: None, include_in_sample=True)
    assert not wire.calls
    assert (
        p_oos["catalog_complete"]
        and p_all["catalog_complete"]
        and p_all["in_sample_coverage"]
    )
    ref = {cid: r for cid, r in both.items() if r["in_sample"]}
    assert set(ref).isdisjoint(oos) and set(ref) | set(oos) == set(both)
    assert {r["match_id"] for r in ref.values()}.isdisjoint(
        r["match_id"] for r in oos.values()
    )
    assert (len(oos), len({r["match_id"] for r in oos.values()})) == (1692, 564)
    assert (len(ref), len({r["match_id"] for r in ref.values()})) == (372, 124)
    assert p_all["top_oos_markets"] == p_oos["top_oos_markets"] == 1692
    assert (
        p_all["included_in_sample_markets"] == 372
        and p_oos["included_in_sample_markets"] == 0
    )

    missing_is, missing_oos = next(iter(ref)), next(iter(oos))
    _, degraded = c.load(
        tmp_path,
        wire,
        lambda **_: None,
        include_in_sample=True,
        condition_ids=[missing_is, missing_oos, cid(1)],
    )
    assert not degraded["catalog_complete"] and degraded["roster_complete"]
    assert degraded["unknown_by_sample"] == {
        "in_sample": [missing_is],
        "oos": [missing_oos],
    }
    assert not degraded["unclassified_unknown_ids"]
    assert degraded["queried_ids"] == 2

    row = next(c.read_rows(p))
    for name, reason in [
        ("oos", "OOS flag"),
        ("in_sample_market", "market sample"),
        ("in_sample", "event-wide sample"),
    ]:
        suspect = row | {name: str(not c.bool_field(row[name]))}
        with pytest.raises(ValueError, match=reason):
            c.blind_markets(
                make_csv(tmp_path / "wrong.csv", [suspect]),
                "full_top",
                include_in_sample=True,
            )
