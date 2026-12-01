from .paper_day_coverage import sample_counts


def test_shared_market_minute_with_disagreeing_queues_and_absent_orders():
    # Same CID one minute later is a new observation. Queue disagreement is counted once.
    both, mixed, unknown, ended, single, idle, unsampled = [
        (1, cid) for cid in "abcdef"
    ] + [(2, "a")]
    roster = {both, mixed, unknown, ended, single, idle, unsampled}
    p = {both: "known", mixed: "unknown", unknown: "unknown", ended: "no_live_order"}
    o = {both: "known", mixed: "known", unknown: "unknown", single: "unknown"}
    report = sample_counts(
        roster, {"P": set(p) | {unsampled}, "O": set(o)}, {"P": p, "O": o}
    )
    assert report["sample_union"] == 5
    assert report["sample_intersection"] == 3
    assert report["sample_union_by_measurement"] == dict(
        only_known=2, only_unknown=2, known_and_unknown=1
    )
    assert report["neither_placed"] == 1
    assert report["models"]["P"]["placed_without_sample"] == 1
    assert report["models"]["P"]["known_including_no_live_order"] == 2
    assert report["models"]["P"]["no_live_order"] == 1
    assert sum(row["cid_minutes"] for row in report["joint"]) == len(roster)
