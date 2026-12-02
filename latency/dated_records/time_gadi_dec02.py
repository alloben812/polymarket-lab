"""Check the December 2 TIME addition and the three Spotify books after resubscription."""

import gzip
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA

from .annual_coverage import digest, stamp
from .annual_signals import HEADLINES, universe
from .recorder import ROOT, entries
from .settlement_history import versions
from .spotify_gap_0832 import HOME, audit_session, path
from .time_headlines_dec01 import EVENT, replay

GAMMA = Path(__file__).with_name("time-gadi-dec02-gamma.json.gz")
SEGMENTS = (
    "01796252400074650000",
    "01796252697558536000",
    "01796252700051036000",
)
CUTOFF = 1796253000016237000


def report():
    assert (
        digest(GAMMA)
        == "3827ac7b1f78bcdf027a65d52c8666101f7fdc6fea04b41620eaa947f848dfea"
    )
    pages = json.loads(gzip.decompress(GAMMA.read_bytes()))
    event = pages[0]["event"]
    (market,) = event["markets"]
    assert str(market["id"]) == "7547084"
    assert market["acceptingOrders"] and market["active"] and not market["closed"]
    assert len(pages) == 2
    for page in pages:
        assert page["event"] == event and str(event["id"]) == EVENT
        assert event["slug"] == HEADLINES["time_poy"] and not event["closed"]
    previous = max(
        (
            r
            for r in versions(ROOT, EVENT, changes_only=False)
            if r["received_ms"] <= CUTOFF // 10**6
        ),
        key=lambda r: r["received_ms"],
    )
    before = {m["conditionId"] for m in previous["event"]["markets"]}
    after = set(event["condition_ids"])
    verification = replay(market, SEGMENTS, before, after)
    assert verification["observed_through_utc"] == stamp(CUTOFF)
    scopes = [universe(HOME, next(entries(path(s)))[-1]) for s in SEGMENTS[:2]]
    spotify = {
        m["condition_id"]: m
        for m in scopes[-1].markets
        if m["family"] == "spotify_wrapped"
    }
    books = audit_session(SEGMENTS[1:], spotify, resume={})
    assert books.confirmed == CUTOFF
    pairs = {
        m["slug"]: stamp(max(books.first_no[c], books.known_since[c]))
        for c, m in spotify.items()
        if c in books.known_since and c in books.first_no
    }
    return dict(
        gamma_previous=[
            stamp(previous["received_ms"] * 10**6),
            previous["response_sha256"],
            len(before),
        ],
        gamma_lists=[
            [stamp(p["received_ms"] * 10**6), p["request"], p["response_sha256"]]
            for p in pages
        ],
        time_family_counts=[
            sum(m["family"] == "time_poy" for m in s.markets) for s in scopes
        ],
        token_counts=[len(s.tokens) for s in scopes],
        time=verification,
        spotify_registered=len(spotify),
        spotify_valid_since=pairs,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
