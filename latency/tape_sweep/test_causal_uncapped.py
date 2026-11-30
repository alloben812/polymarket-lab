import gzip
from hashlib import sha256
import json
from pathlib import Path

import pytest

from latency.tape_sweep import causal_uncapped as analysis, uncapped, fetch


def test_verified_export_preserves_page_and_cap_ties(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RETAIN", 2)
    rows = [
        [11, 1, 0, 0.5, 10, "synthetic"],
        [10, 1, 0, 0.6, 10, "synthetic"],
        [10, 1, 0, 0.3, 10, "synthetic"],
        [10, 1, 0, 0.4, 10, "synthetic"],
        [8, 1, 0, 0.1, 10, "synthetic"],
    ]
    rec, totals = uncapped.export_market(
        dict(cid="m", fam="f", rank=1), [rows[:2], rows[2:3], rows[3:]], 5, 19, tmp_path
    )
    assert totals["older_rows"] == 3 and rec["truncated"] is False
    ordered, digest = analysis.estimator_rows(tmp_path / "m.jsonl.gz")
    assert ordered == [rows[i] for i in (4, 3, 2, 1, 0)]
    assert (
        digest
        == sha256(
            json.dumps(sorted(rows, key=lambda r: r[0]), separators=(",", ":")).encode()
        ).hexdigest()
    )
    p = tmp_path / "m.jsonl.gz"
    p.write_bytes(gzip.compress(b"[]", mtime=1))
    assert analysis.estimator_rows(p) == ([], sha256(b"[]").hexdigest())


def test_cohort_rejects_misaligned_coverage():
    old = [
        dict(
            family=f"f{i}",
            frozen_metrics_full={},
            coverage={k: 0 for k in uncapped.FIELDS},
        )
        for i in range(82)
    ]
    counts = {x["family"]: dict(x["coverage"]) for x in old}
    full = dict(families=old, r_eff=150, markets=12300, coverage={"rows": 17})
    result = dict(r_eff=150, markets_failed=0, families=82, markets_used=12300, rows=17)
    assert len(analysis.source_checks(full, counts, result)) == 82
    counts["f5"]["older_rows"] += 1
    with pytest.raises(ValueError, match="family full-tape coverage"):
        analysis.source_checks(full, counts, result)


def test_final_report_counts_and_hashes():
    root = Path(__file__).parent
    path = root / (analysis.OUTPUT + ".json")
    report = json.loads(path.read_bytes())
    md = (root / (analysis.OUTPUT + ".md")).read_text()
    assert sha256(path.read_bytes()).hexdigest() in md
    assert (
        sha256((root / "families_uncapped.json").read_bytes()).hexdigest()
        == report["sources"]["full_report_sha256"]
    )
    assert report["cap"] is None and report["pre_registered"] is False
    assert (
        report["r_eff"],
        report["rows"],
        report["markets"],
        len(report["families"]),
    ) == (150, 14_079_901, 12_300, 82)
    assert (
        sum(pair["frozen"]["events"] for pair in report["families"].values())
        == report["frozen_events"]
        == 3158
    )
    assert (
        sum(pair["causal"]["events"] for pair in report["families"].values())
        == report["causal_events"]
    )
    assert report["frozen_candidates"] == ["soccer-top-ml"]
    for side in ("frozen", "causal"):
        passed = []
        for name, pair in report["families"].items():
            item = pair[side]
            summaries = item["rules"]
            assert set(summaries) == {"R1", "R2"}
            passing = item["condition_1"] and any(
                r["early_usd"] > 0
                and r["late_usd"] > 0
                and r["ci90_total_usd"][0] > 0
                and (r["largest_cluster_share"] or 1) <= 0.3
                and r["clusters_filled"] >= 10
                for r in summaries.values()
            )
            assert passing == item["passes"]
            if passing:
                passed.append(name)
        assert sorted(passed) == report[side + "_candidates"]
    assert "Порог применяется к выборке с ограничением до 4 000" not in md
    assert "## Что изменилось у soccer-top-ml" in md
    assert "0x" not in path.read_text()
