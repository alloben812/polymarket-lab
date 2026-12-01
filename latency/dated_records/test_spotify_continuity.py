import gzip
import json

from . import spotify_continuity
from .annual_signals import index
from .recorder import Ledger, Segment, Universe, raw
from .spotify_gap_0832 import TWO_DAYS
from .test_annual_windows import levels, market


def test_projection_across_seals_gaps_and_missing_pairs(tmp_path, monkeypatch):
    markets = [
        dict(
            market("one", "main", "1", "2"), family="spotify_wrapped", role="headline"
        ),
        dict(market("two", "album", "3", "4"), family="spotify_wrapped", role="side"),
    ]
    catalog = tmp_path / "fixed.json.gz"
    catalog.write_bytes(gzip.compress(raw({"markets": markets})))
    home = tmp_path / "recorder"
    ledger = Ledger(Universe(markets))
    session = 1_000_000_000

    def frames(start, end, events):
        segment = Segment(
            home, start, start, ledger, session, None if start == session else start
        )
        for t, frame in events:
            segment.add(["frame", t, t, frame])
            ledger.ingest(t, frame)
        segment.add(["heartbeat", end, end, None])
        segment.close(end, end, end, "rotate")

    def m(i, t):
        return ["m", i, t // 10**6, ["0.5", "30"], ["0.8", "20"]]

    def refresh():
        scans = index(home, tmp_path / "index")
        return spotify_continuity.publish(tmp_path, scans, catalog)

    assert refresh()["state"] == "unavailable"
    t = session
    frames(t, t + 10, [(t, [levels(0, t), levels(2, t), m(3, t)])])
    first = refresh()
    assert first["state"] == "ok" and first["groups"]["headline"]["valid"] == 0
    assert first["groups"]["side"]["all_48h_ns"] == t + TWO_DAYS
    panel = tmp_path / "spotify-continuity.json"
    cache = tmp_path / "annual-index-v1/spotify-book-resume-v1.json.gz"
    for malformed in (b"truncated", b"[]", b'{"last_segment_start_ns":"wrong"}'):
        panel.write_bytes(malformed)
        assert refresh() == first
    for damaged in (b"truncated", gzip.compress(b'{"segments":[]}')):
        cache.write_bytes(damaged)
        assert refresh() == first
    saved = json.loads(gzip.decompress(cache.read_bytes()))
    del saved["replay"]["first_no"]
    cache.write_bytes(gzip.compress(raw(saved)))
    assert refresh() == first
    first_cut = index(home, tmp_path / "index")
    real = spotify_continuity.audit_session
    replayed = []

    def observed(names, *args, **kwargs):
        replayed.extend(names)
        return real(names, *args, **kwargs)

    monkeypatch.setattr(spotify_continuity, "audit_session", observed)
    assert refresh() == first and not replayed
    frames(t + 10, t + 20, [(t + 11, [m(1, t + 11)]), (t + 12, [["s", 2, 0, [], []]])])
    second = refresh()
    assert len(replayed) == 1
    assert second["groups"]["headline"]["all_48h_ns"] == t + 11 + TWO_DAYS
    assert second["groups"]["side"]["valid"] == 0
    frames(t + 20, t + 30, [(t + 21, [levels(2, t + 21)])])
    assert refresh()["groups"]["side"]["all_48h_ns"] == t + 21 + TWO_DAYS
    assert (
        spotify_continuity.publish(tmp_path, first_cut, catalog)["sealed_through_ns"]
        == t + 30
    )

    (home / "gaps.jsonl").write_text(
        json.dumps(dict(kind="gap_start", since_ns=t + 30, reason="disconnect"))
    )
    gap = refresh()
    assert gap["state"] == "gap" and gap["groups"]["headline"]["all_48h_ns"] is None

    session = t + 40
    ledger = Ledger(Universe(markets[:1]))
    frames(session, session + 10, [(session, [levels(0, session), m(1, session)])])
    latest = refresh()
    assert latest["groups"]["headline"]["all_48h_ns"] == session + TWO_DAYS
    assert (
        latest["groups"]["side"]["registered"] == 1
        and latest["groups"]["side"]["valid"] == 0
    )
    assert latest["session_start_ns"] == session

    # A new seal with no confirmation must mask the old projection, even
    # inside the same session when a previous refresh already published it.
    empty = Segment(home, session + 10, session + 10, ledger, session, session + 10)
    empty.close(session + 20, session + 20, None, "rotate")
    no_time = refresh()
    assert no_time["state"] == "unavailable" and no_time["sealed_through_ns"] is None
    assert no_time["groups"]["headline"]["all_48h_ns"] is None
    (home / "segments" / f"{session + 10:020d}.jsonl.zst").unlink()
    frames(session + 10, session + 20, [])
    for p in (home / "segments").glob(f"{session:020d}.*"):
        p.unlink()
    missing = refresh()
    assert (
        missing["state"] == "unavailable"
        and missing["reason"] == "missing_session_start"
    )
    assert missing["groups"]["headline"]["valid"] is None
