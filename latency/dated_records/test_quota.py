import json

from latency import panel_progress, status as panel
from . import quota


def test_first_observed_threshold_survives_growth_decline_and_measurement_failure(
    tmp_path, monkeypatch
):
    data = tmp_path
    root = data / "dated-records"
    root.mkdir()
    (root / "STOP").touch()
    assert quota.status(data)["state"] == "unknown"
    assert not (data / "status").exists()
    sizes = iter(
        [quota.THRESHOLD - 1, quota.THRESHOLD, quota.THRESHOLD + 4096, None, 1024]
    )

    def measure(path):
        assert path == root
        n = next(sizes)
        if n is None:
            raise RuntimeError("directory could not be fully measured")
        return n

    monkeypatch.setattr(quota, "allocated_bytes", measure)
    before = quota.observe(data)
    assert before["state"] == "below" and not before["newly_reached"]
    assert before["first_at_or_above"] is None
    at = quota.observe(data)
    assert at["state"] == "above" and at["newly_reached"]
    assert at["quota_bytes"] == 1_500_000_000 and at["threshold_bytes"] == 1_200_000_000
    first = dict(allocated_bytes=1_200_000_000, observed_utc=at["observed_utc"])
    assert at["first_at_or_above"] == first
    for expected in ("above", "unknown", "below"):
        row = quota.observe(data)
        assert row["state"] == expected and not row["newly_reached"]
        assert quota.status(data)["first_at_or_above"] == first
    assert (root / "STOP").is_file()
    assert {p.name for p in root.iterdir()} == {"STOP"}


def test_panel_reads_quota_with_recorder_absent_or_paused(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "DATA", tmp_path)
    monkeypatch.setattr(panel, "jobs", lambda: {})
    unknown = panel.snapshot()["dated_quota"]
    assert unknown["state"] == "unknown" and unknown["allocated_bytes"] is None
    assert "неизвестно" in panel_progress.progress(tmp_path)["dated-quota"]["counter"]
    (tmp_path / "dated-records").mkdir()
    (tmp_path / "dated-records" / "STOP").touch()
    monkeypatch.setattr(quota, "allocated_bytes", lambda _: quota.THRESHOLD + 1)
    measured = quota.observe(tmp_path)
    feed = panel.snapshot()["dated_quota"]
    assert feed["first_at_or_above"] == measured["first_at_or_above"]
    assert (
        "1 200 000 001" in panel_progress.progress(tmp_path)["dated-quota"]["counter"]
    )
    file = tmp_path / "status" / quota.RECEIPT
    value = json.loads(file.read_bytes())
    value["first_at_or_above"] = {
        "allocated_bytes": quota.THRESHOLD,
        "observed_utc": "bad UTC",
    }
    file.write_text(json.dumps(value))
    assert panel.snapshot()["dated_quota"]["state"] == "unknown"
