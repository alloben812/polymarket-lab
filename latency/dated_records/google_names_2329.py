"""Reproduce four Google side-market catalog changes and both recorder interruptions."""

import gzip
import json
from pathlib import Path

from .recorder import Depth, entries
from .settlement_history import versions
from .spotify_continuity import groups
from .spotify_gap_0832 import CATALOG, HOME, audit_session, digest, stamp, universe

SEGMENTS = (
    "01796167500014405000",
    "01796167663344270000",
    "01796167749600633000",
    "01796167800024129000",
)
PAGE = Path(__file__).with_name("google-names-gamma-2329.json.gz")


def check():
    page = json.loads(gzip.decompress(PAGE.read_bytes()))
    target = {e["market"]["conditionId"]: e for e in page["events"]}
    assert len(target) == 4 and page["received_ms"] == 1796167731152
    assert (
        page["response_sha256"]
        == "0691a9c0171fd349ced3dee308c01df53092c7fdf4042a78cf30e963769c169a"
    )
    frozen = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
    }
    markets = {}
    for cid, e in target.items():
        row = e["market"]
        assert not e["closed"] and not row["closed"] and row["acceptingOrders"]
        prior = next(
            r
            for r in reversed(
                list(versions(HOME.parent, str(e["id"]), changes_only=False))
            )
            if r["received_ms"] < page["received_ms"]
        )
        old = next(
            (m for m in prior["event"]["markets"] if m["conditionId"] == cid), None
        )
        if old:
            assert old["slug"] == frozen[cid]["slug"] and json.loads(
                old["clobTokenIds"]
            ) == json.loads(row["clobTokenIds"])
        else:
            assert cid not in frozen
        markets[cid] = dict(
            event=e["id"],
            slug=row["slug"],
            old_slug=old["slug"] if old else None,
            prior_gamma_utc=stamp(prior["received_ms"] * 10**6),
            prior_gamma_sha256=prior["response_sha256"],
            tokens=json.loads(row["clobTokenIds"]),
            first_after_rotation={},
            before_rotation={},
            trades=[],
        )
    files = {p.name: digest(p) for p in (CATALOG, PAGE)}
    previous = None
    cuts = []
    for number, name in enumerate(SEGMENTS):
        path = HOME / "segments" / (name + ".jsonl.zst")
        files[path.name] = digest(path)
        first = None
        for kind, t, _, r in entries(path):
            if kind == "header":
                scope = universe(HOME, r)
                sc = {m["condition_id"]: m for m in scope.markets}
                f = HOME / "universes" / (r["market_sha256"] + ".json.zst")
                files[f.name] = digest(f)
                if number == 2:
                    assert previous is not None
                    assert {
                        c
                        for c in previous.keys() | sc.keys()
                        if previous.get(c) != sc.get(c)
                    } == target.keys()
                    for cid, d in markets.items():
                        assert (
                            sc[cid]["tokens"] == d["tokens"]
                            and sc[cid]["slug"] == d["slug"]
                        )
                        if cid in previous:
                            assert {
                                k
                                for k in previous[cid]
                                if previous[cid][k] != sc[cid][k]
                            } == {"slug"}
                        else:
                            assert not d["old_slug"]
                previous = sc
                indexes = {
                    scope.tokens[token]["i"]: (cid, side)
                    for cid in target.keys() & sc.keys()
                    for side, token in zip(
                        sc[cid]["outcomes"], sc[cid]["tokens"], strict=True
                    )
                }
            if kind in ("frame", "heartbeat") and first is None:
                first = t
            if kind == "end":
                cuts.append(
                    dict(
                        segment=name,
                        first_wire=first,
                        last_wire=r["confirmed_ns"],
                        reason=r["reason"],
                        subscriptions=len(sc),
                    )
                )
            if kind != "frame":
                continue
            for update in r:
                tag, index = update[:2]
                if index not in indexes:
                    continue
                cid, side = indexes[index]
                d = markets[cid]
                if tag == "t":
                    d["trades"].append(
                        [
                            stamp(t),
                            side,
                            *update[3:6],
                            update[-1].get("transaction_hash"),
                        ]
                    )
                    continue
                if tag == "s":
                    assert side == "Yes"
                    depth = Depth()
                    depth.apply(update, t)
                    book = depth.levels()
                    if book is None:
                        continue
                    top = [next(iter(book[k]), None) for k in ("bids", "asks")]
                elif tag == "m":
                    assert side == "No"
                    top = update[3:5]
                else:
                    continue
                if number == 1:
                    d["before_rotation"].setdefault(side, [stamp(t), *top])
                if number >= 2:
                    d["first_after_rotation"].setdefault(side, [stamp(t), *top])
    gaps = [json.loads(line) for line in (HOME / "gaps.jsonl").read_text().splitlines()]
    for i in (0, 1):
        g = cuts[i]
        after = cuts[i + 1]["first_wire"]
        a, b = [r for r in gaps if r["since_ns"] == g["last_wire"]]
        assert (
            a["kind"] == "gap_start"
            and b["kind"] == "gap_end"
            and a["reason"] == b["reason"] == g["reason"]
            and b["end_ns"] == after
        )
        g.update(detected=a["detected_ns"], interruption_ns=after - g["last_wire"])
    assert cuts[-1]["last_wire"] == 1796168100013239000
    assert all(
        set(d["first_after_rotation"]) == {"Yes", "No"} for d in markets.values()
    )
    roster = {cid: m for cid, m in frozen.items() if m["family"] == "spotify_wrapped"}
    restored = audit_session(SEGMENTS[2:], roster)
    starts = {
        cid: max(t, restored.first_no[cid])
        for cid, t in restored.known_since.items()
        if cid in restored.first_no
    }
    return dict(
        gamma_received=stamp(page["received_ms"] * 10**6),
        gamma_body_sha256=page["response_sha256"],
        cutoff=stamp(cuts[-1]["last_wire"]),
        source_segments=cuts,
        spotify=groups(roster, starts),
        markets=markets,
        input_sha256=files,
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
