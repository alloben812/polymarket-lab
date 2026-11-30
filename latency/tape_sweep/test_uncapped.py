from collections import Counter
import gzip
import json
import subprocess
import sys

import pytest

from latency.tape_sweep import fetch, finalize, uncapped


def trade(stamp, price=0.4, tag="anon00000001"):
    return [stamp, 1, 0, price, 10.0, tag]


def test_full_rows_keep_same_second_api_order_and_turnover(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RETAIN", 2)
    market = dict(cid="fixture", fam="other", rank=1)
    pages = [
        [trade(10, tag="a"), trade(9, tag="b")],
        [trade(9, tag="c"), trade(8, tag="d")],
    ]
    row, c = uncapped.export_market(market, pages, 4, 16.0, tmp_path)
    assert row["rows"] == 4 and row["usd"] == 16 and not row["truncated"]
    assert (
        c["older_usd"] == 8 and c["older_rows"] == 2 and c["previously_truncated"] == 1
    )
    assert [v[5] for v in finalize.loadfile(tmp_path / "fixture.jsonl.gz")] == [
        "d",
        "b",
        "c",
        "a",
    ]


@pytest.mark.parametrize(
    "pages,n,usd",
    [
        ([[trade(9)], [trade(10)]], 2, 8.0),
        ([[trade(9)]], 2, 4.0),
        ([[trade(9)]], 1, 40.0),
    ],
)
def test_refuses_incomplete_or_inconsistent_tapes(tmp_path, pages, n, usd):
    with pytest.raises(ValueError):
        uncapped.export_market(
            dict(cid="fixture", fam="other", rank=1), pages, n, usd, tmp_path
        )
    assert not list(tmp_path.iterdir())


def test_same_frozen_scripts_detect_the_event_outside_registered_prefix(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(fetch, "RETAIN", 4)
    m = dict(
        cid="m", fam="other", rank=1, vol=100.0, slug="m", part="early", op=[1.0, 0.0]
    )
    uni = dict(
        families={"other": dict(markets=3, volume=300.0)}, markets=3, volume=300.0
    )
    # The earlier jump is outside the primary input; a real trade at 106s maps into the 5–10s cell.
    ordered = [trade(s) for s in (1, 2, 3, 4, 5)] + [
        trade(100, 0.6),
        trade(106, 0.48),
        trade(700, 0.65),
    ]
    api = list(reversed(ordered))
    scripts = []
    for name in finalize.SCRIPTS:
        p = tmp_path / name
        p.write_bytes(fetch.blob(name))
        scripts.append(p)
    sample_file = tmp_path / "sample.json"
    sample_file.write_text(json.dumps([m]))

    def frozen(tapes, out):
        out.mkdir()
        (out / "universe.json").write_text(json.dumps(uni))
        ev = out / "events.jsonl.gz"
        for script, args in zip(
            scripts,
            [(sample_file, tapes, ev), (sample_file, tapes, ev, out), (out,)],
            strict=True,
        ):
            subprocess.run(
                [sys.executable, "-I", str(script), *map(str, args)],
                check=True,
                capture_output=True,
            )
        return json.loads((out / "families.json").read_bytes()), json.loads(
            (out / "summary.json").read_bytes()
        )

    capped = tmp_path / "capped"
    capped.mkdir()
    with gzip.open(capped / "m.jsonl.gz", "wt") as f:
        json.dump(sorted(api[:4], key=lambda t: t[0]), f)
    (capped / "status.jsonl").write_text(
        json.dumps(
            dict(
                cid="m",
                fam="other",
                rank=1,
                rows=4,
                truncated=True,
                usd=round(sum(r[3] * r[4] for r in api[:4]), 2),
            )
        )
        + "\n"
    )
    base, primary = frozen(capped, tmp_path / "registered")
    full = tmp_path / "full"
    full.mkdir()
    status, counts = uncapped.export_market(
        m, [api[:3], api[3:]], len(api), sum(r[3] * r[4] for r in api), full
    )
    (full / "status.jsonl").write_text(json.dumps(status) + "\n")
    actual, summary = frozen(full, tmp_path / "posthoc")
    assert primary["events"] == 0 and summary["events"] == 1
    out = uncapped.report(
        [m], actual, base, summary, {"other": Counter(counts)}, {}, {}
    )
    assert out["coverage"]["older_rows"] == 4
    assert out["coverage"]["tape_usd"] == pytest.approx(sum(r[3] * r[4] for r in api))
    metrics = out["families"][0]["weekly_usd"]
    assert metrics["turnover_after5s_per_week"]["difference"] > 0
    assert metrics["turnover_after5s_per_week"]["full_family_scaled"] == pytest.approx(
        3 * metrics["turnover_after5s_per_week"]["full"]
    )
    assert out["families"][0]["frozen_metrics_full"]["top3_wallets"]
    assert "anon000000" not in json.dumps(out)
    assert uncapped.tables(out, "frozen table").startswith("# " + uncapped.LABEL)
    bad = [dict(base[0], rows=3)]
    with pytest.raises(ValueError, match="inputs disagree"):
        uncapped.report([m], actual, bad, summary, {"other": Counter(counts)}, {}, {})


def test_receipt_requires_both_published_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "HERE", tmp_path)
    receipt = {"sha256": {}}
    for name in ("families_uncapped.json", "tables_uncapped.md"):
        path = tmp_path / name
        path.write_text(name)
        receipt["sha256"][name] = uncapped.sha_file(path)
    fetch.atomic_json(tmp_path / "complete.json", receipt)
    assert uncapped.published_receipt(tmp_path) == receipt
    (tmp_path / "tables_uncapped.md").write_text("changed")
    assert uncapped.published_receipt(tmp_path) is None
    fetch.atomic_json(tmp_path / "complete.json", {"sha256": {}})
    assert uncapped.published_receipt(tmp_path) is None
