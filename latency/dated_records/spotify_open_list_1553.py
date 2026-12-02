"""Compare two sealed Gamma list observations with direct settlements and the live subscription."""

from collections import Counter
from decimal import Decimal
import gzip
import json

from .spotify_catalog_1522 import BAD_BUNNY, CATALOG, HOME, LISTING, gamma
from .spotify_gap_0832 import digest, entries, path, stamp, universe

FRESH = LISTING.with_name("spotify-list-1553-20261202.json.gz")
SEGMENT = "01796226600013649000"


def receipt():
    assert digest(LISTING) == "c7f1edb0c13f0ece46cc831f0bab0091ce1ee997b160fe15686d87251dbf6737"
    assert digest(FRESH) == "552aaaab4fcabef28d587b10eed4f021e42f43d9c99c71873c404412203ce542"
    first, fresh = (json.loads(gzip.decompress(p.read_bytes())) for p in (LISTING, FRESH))
    scan = fresh["completed_scan"]
    assert all(fresh[k] == v for k, v in scan["source"].items())
    assert scan["exhausted"] and scan["pages"] == 1 and fresh["next_cursor"] is None
    assert first["request"] == fresh["request"] and first["received_ms"] < fresh["received_ms"]
    catalog = json.loads(gzip.decompress(CATALOG.read_bytes()))
    scope = {m["condition_id"]: m for m in catalog["markets"] if m["family"] == "spotify_wrapped"}
    rows, _ = gamma(scope)
    old_ids = {e["id"] for e in first["events"]}
    ids = {e["id"] for e in fresh["events"]}
    assert ids == set(fresh["event_ids"]) & {m["event_id"] for m in rows.values()}
    assert ids < old_ids
    h, footer = [r for kind, _, _, r in entries(path(SEGMENT)) if kind in ("header", "end")]
    assert footer["reason"] == "rotate" and int(SEGMENT) <= fresh["received_ms"] * 10**6 <= footer["confirmed_ns"]
    u = universe(HOME, h)
    subscribed = {m["condition_id"] for m in u.markets}
    missing = {}
    for eid in sorted(old_ids - ids):
        members = {c for c, m in rows.items() if m["event_id"] == eid}
        unknown = {c for c in members if rows[c]["closed_winner"] is None}
        assert unknown == members & subscribed and all(rows[c]["role"] == "side" for c in members)
        missing[eid] = dict(
            slug=rows[min(members)]["event_slug"], markets=len(members),
            prior_no=sum(rows[c]["closed_winner"] == "No" for c in members),
            subscribed_without_confirmed_outcome=len(unknown),
        )
    present = Counter()
    for e in fresh["events"]:
        assert not e["closed"]
        assert {m["conditionId"] for m in e["markets"]} == {c for c, m in rows.items() if m["event_id"] == e["id"]}
        for m in e["markets"]:
            c = m["conditionId"]
            assert json.loads(m["outcomes"]) == rows[c]["outcomes"]
            result = None
            if m["closed"]:
                prices = list(map(Decimal, json.loads(m["outcomePrices"])))
                assert sorted(prices) == [0, 1]
                result = rows[c]["outcomes"][prices.index(1)]
            assert result == rows[c]["closed_winner"]
            present[result or "unconfirmed"] += 1
            if c == BAD_BUNNY:
                assert not m["closed"] and m["closedTime"] is None and m["umaResolutionStatus"] == "resolved"
                assert json.loads(m["outcomePrices"]) == ["0.9995", "0.0005"]
    return dict(
        earlier_observed=stamp(first["received_ms"] * 10**6), observed=stamp(fresh["received_ms"] * 10**6),
        earlier_events=len(old_ids), current_events=len(ids), market_states_present=present,
        missing_from_open_list=missing, actual_subscriptions=len(subscribed),
        spotify_subscriptions=len(subscribed & scope.keys()), segment_sealed=stamp(footer["confirmed_ns"]),
        upstream=scan["source"], earlier_upstream_sha256=first["response_sha256"], universe_sha256=u.digest,
        sha256={p.name: digest(p) for p in (FRESH, LISTING, CATALOG, path(SEGMENT))},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, ensure_ascii=False))
