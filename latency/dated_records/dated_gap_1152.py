"""Verify two December 1 receive gaps, Seattle's next decision and Spotify reseeding."""

from decimal import Decimal
import gzip
import json
from pathlib import Path

from .annual_coverage import CATALOG, digest, stamp
from .annual_signals import universe
from .precipitation_window import LIMIT
from .recorder import S, entries, replay
from .spotify_gap_0832 import HOME, TWO_DAYS, audit_session, path

BEFORE = "01796125801166371000"
MIDDLE = "01796125893920246000"
AFTER = ("01796125971147463000", "01796126100008183000")
GRID = 1796125980 * S  # 11:53 UTC
CLM = Path(__file__).with_name("seattle-clm-1131-20261201.json")


def spotify(report, scope, *, session_continues):
    out = {}
    for role in ("headline", "side"):
        ids = {cid for cid, r in scope.items() if r["role"] == role}
        seen = ids & report.first_yes.keys()
        current = ids & report.known_since.keys()

        def span(times):
            return [stamp(min(times)), stamp(max(times))] if times else []

        out[role] = dict(
            registered=len(ids),
            seeded=len(seen),
            first_yes=span([report.first_yes[k] for k in seen]),
            first_sized_no_top=span([report.first_no[k] for k in seen]),
            valid_at_session_end=len(current),
            still_continuous_from_first=sum(
                report.known_since.get(k) == report.first_yes[k] for k in seen
            ),
        )
        if session_continues:
            out[role]["yes_seeded_by_115300"] = sum(
                report.first_yes[k] <= GRID for k in seen
            )
            out[role]["earliest_latest_continuous_48h_if_no_further_gaps"] = span(
                [report.known_since[k] + TWO_DAYS for k in current]
            )
    return out


def seattle(clm):
    scope = {
        r["condition_id"]: {
            "tokens": [r["yes_token"], r["no_token"]],
            "outcomes": ["Yes", "No"],
        }
        for r in clm.values()
    }
    middle = audit_session([MIDDLE], scope, final_reason="stream_no_receipts")
    current = audit_session(AFTER, scope)
    moments = {s: {GRID - 5 * S, GRID} for s in clm}
    for kind, t, _, payload in entries(path(AFTER[0])):
        if kind == "header":
            u = universe(HOME, payload)
            indexes = {u.tokens[r["yes_token"]]["i"]: s for s, r in clm.items()}
        if kind == "frame" and GRID - 5 * S < t <= GRID:
            for kind_id, i, *_ in payload:
                if i in indexes and kind_id in ("d", "s"):
                    moments[indexes[i]].add(t)
    out = {}
    for station, src in clm.items():
        cid = src["condition_id"]

        def get(t):
            book = replay(HOME, src["yes_token"], t)
            if book["state"] != "observed" or book["mirror"]:
                raise ValueError("no direct valid YES depth")
            return {Decimal(p): Decimal(q) for p, q in book["asks"]}

        missing = replay(HOME, src["yes_token"], GRID - 60 * S)
        if missing["state"] != "unknown":
            raise ValueError("11:52 grid unexpectedly observed")
        window = [get(t) for t in sorted(moments[station])]
        stable = {
            p: min(r[p] for r in window)
            for p in window[0]
            if p <= LIMIT and all(p in r for r in window)
        }
        top = min(window[-1])
        out[station] = dict(
            prior_grid_1152=missing["reason"],
            first_return_yes_no=[
                stamp(middle.first_yes[cid]),
                stamp(middle.first_no[cid]),
            ],
            second_return_yes_no=[
                stamp(current.first_yes[cid]),
                stamp(current.first_no[cid]),
            ],
            direct_yes_1153=[str(top), str(window[-1][top])],
            stable_best_eligible_yes=None
            if not stable
            else [str(min(stable)), str(stable[min(stable)])],
            stable_yes_levels=len(stable),
            stable_yes_shares=str(sum(stable.values(), Decimal(0))),
            depth_change_times_in_5s=[
                stamp(t) for t in sorted(moments[station] - {GRID - 5 * S, GRID})
            ],
        )
    return out


def receipt():
    source = json.loads(gzip.decompress(CATALOG.read_bytes()))
    scope = {
        r["condition_id"]: r
        for r in source["markets"]
        if r["family"] == "spotify_wrapped"
    }
    initial = next(item for kind, _, _, item in entries(path(BEFORE)) if kind == "end")
    if initial["reason"] != "stream_no_receipts":
        raise ValueError("unexpected end of first session")
    middle = audit_session([MIDDLE], scope, final_reason="stream_no_receipts")
    final = audit_session(AFTER, scope)
    brackets = [
        (initial["confirmed_ns"], middle.first_wire),
        (middle.confirmed, final.first_wire),
    ]
    logs = [
        r
        for line in (HOME / "gaps.jsonl").read_text().splitlines()
        if (r := json.loads(line))["since_ns"] in {a for a, _ in brackets}
    ]
    observed = {
        (r["since_ns"], r["end_ns"])
        for r in logs
        if r["kind"] == "gap_end" and r["end_ns"] > r["since_ns"]
    }
    if set(brackets) != observed:
        raise ValueError("wire gap bounds and gap journal disagree")
    return dict(
        cutoff=stamp(final.confirmed),
        input_sha256={
            f.name: digest(f)
            for f in [CATALOG, CLM, *(path(n) for n in (BEFORE, MIDDLE, *AFTER))]
        },
        receive_gaps=[
            dict(
                last_confirmed=stamp(a),
                first_return=stamp(b),
                unknown_seconds=str(Decimal(b - a) / S),
            )
            for a, b in brackets
        ],
        gap_markers=logs,
        spotify_middle=spotify(middle, scope, session_continues=False),
        spotify_final=spotify(final, scope, session_continues=True),
        seattle=seattle(json.loads(CLM.read_bytes())["sources"]),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
