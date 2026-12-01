"""Replay fixed, sealed Spotify books across the 08:32 UTC interruption on December 1."""

import argparse
from collections import Counter
import gzip
import json
from typing import NamedTuple

from .annual_coverage import CATALOG, digest, stamp
from .annual_signals import universe
from .recorder import Depth, ROOT, S, entries

HOME = ROOT / "recorder"
PRE_GAP = "01796113800002269000"
SESSIONS = (
    ("01796085002031027000",),
    ("01796101257065748000",),
    ("01796113934900789000", "01796114100015924000"),
)
TWO_DAYS = 48 * 3600 * S


class SessionBooks(NamedTuple):
    first_wire: int
    confirmed: int
    first_yes: dict
    first_no: dict
    known_since: dict
    losses: dict
    open_losses: dict


def path(name):
    return HOME / "segments" / (name + ".jsonl.zst")


def audit_session(names, scope, *, final_reason="rotate", home=HOME, resume=None):
    """Continue only within one verified session. Fixed receipts always start empty."""
    saved = resume or {}
    depths = {cid: Depth(**fields) for cid, fields in saved.get("depths", {}).items()}
    first_yes = saved.get("first_yes", {})
    first_no = saved.get("first_no", {})
    known_since = saved.get("known_since", {})
    losses = {}
    open_losses = {}
    first_wire = saved.get("first_wire")
    session = saved.get("session")
    prior_confirmed = saved.get("confirmed")
    for name in names:
        seal = None
        for kind, now, _, item in entries(home / "segments" / (name + ".jsonl.zst")):
            if kind == "header":
                u = universe(home, item)
                indexes = {}
                for m in u.markets:
                    cid = m["condition_id"]
                    if cid not in scope:
                        continue
                    expected = scope[cid]
                    if (m["tokens"], m["outcomes"]) != (
                        expected["tokens"],
                        expected["outcomes"],
                    ):
                        raise ValueError("changed token or outcome binding")
                    for side, token in zip(m["outcomes"], m["tokens"], strict=True):
                        indexes[u.tokens[token]["i"]] = cid, side.casefold()
                if len(indexes) != 2 * len(scope):
                    raise ValueError("incomplete Spotify subscription")
                if session is None:
                    if item["session"] != now or item["checkpoints"]:
                        raise ValueError("fresh session required")
                    session = now
                elif item["session"] != session or now != prior_confirmed:
                    raise ValueError("unexpected interruption at rotation")
            elif kind in ("frame", "heartbeat") and first_wire is None:
                first_wire = now

            if kind == "frame":
                touched = set()
                for update in item:
                    tag, index = update[:2]
                    if index not in indexes:
                        continue
                    cid, side = indexes[index]
                    if tag == "m" and side == "no":
                        first_no.setdefault(cid, now)
                    if tag in ("s", "d") and side == "yes":
                        depth = depths.setdefault(cid, Depth())
                        depth.apply(update, now)
                        touched.add(cid)
                for cid in touched:
                    valid = depths[cid].levels() is not None
                    if valid:
                        first_yes.setdefault(cid, now)
                        known_since.setdefault(cid, now)
                        if cid in open_losses:
                            start = open_losses.pop(cid)
                            if now > start:
                                losses.setdefault(cid, []).append([start, now])
                    elif cid in known_since:
                        del known_since[cid]
                        open_losses[cid] = now
            if kind == "end":
                seal = item
                prior_confirmed = item["confirmed_ns"]
        expected_reason = final_reason if name == names[-1] else "rotate"
        if seal is None or seal["reason"] != expected_reason:
            raise ValueError("unexpected segment footer")
    if resume is not None:
        resume.update(
            session=session,
            confirmed=prior_confirmed,
            first_wire=first_wire,
            depths={cid: vars(book) for cid, book in depths.items()},
            first_yes=first_yes,
            first_no=first_no,
            known_since=known_since,
        )
    elif first_yes.keys() != first_no.keys():
        raise ValueError("unequal coverage of full YES books and direct NO tops")
    return SessionBooks(
        first_wire,
        prior_confirmed,
        first_yes,
        first_no,
        known_since,
        losses,
        open_losses,
    )


def measure(include_markets):
    scope = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    prior = next(item for kind, _, _, item in entries(path(PRE_GAP)) if kind == "end")
    if prior["reason"] != "stream_receipt_clock_or_silence":
        raise ValueError("previous session did not end with the recorded interruption")
    old, middle, current = (audit_session(names, scope) for names in SESSIONS)
    receipt, cutoff, first_yes, first_no, current_start, losses, still_unknown = current
    if not old.first_yes.keys() == middle.first_yes.keys() == first_yes.keys():
        raise ValueError("direct book cohort changed")
    roles = {}
    for role in ("headline", "side"):
        ids = {c for c in scope if scope[c]["role"] == role}
        seen = ids & first_yes.keys()

        def span(values):
            observed = [values[c] for c in seen if c in values]
            return [stamp(min(observed)), stamp(max(observed))]

        roles[role] = dict(
            registered=len(ids),
            seeded=len(seen),
            no_first_seed=len(ids - seen),
            first_yes=span(first_yes),
            first_no_top=span(first_no),
            first_yes_and_no_same_receipt=sum(
                first_yes[c] == first_no[c] for c in seen
            ),
            valid_at_cutoff=len(seen & current_start.keys()),
            continuously_valid_since_first_yes=sum(
                current_start.get(c) == first_yes[c] for c in seen
            ),
            legs_with_later_gaps=len(seen & (losses.keys() | still_unknown.keys())),
            later_gaps=sum(
                len(losses.get(c, [])) + int(c in still_unknown) for c in seen
            ),
            uninterrupted_depth_48h_earliest_and_latest=span(
                {c: t + TWO_DAYS for c, t in current_start.items()}
            ),
        )
    inputs = [path(n) for group in SESSIONS for n in group] + [path(PRE_GAP), CATALOG]
    last_confirmed = prior["confirmed_ns"]
    groups = Counter(first_yes.values())
    doc = dict(
        inputs_sha256={p.name: digest(p) for p in inputs},
        cutoff=stamp(cutoff),
        previous_last_confirmed=stamp(last_confirmed),
        first_new_frame=stamp(receipt),
        gap_seconds=(receipt - last_confirmed) / S,
        first_yes_receipts=[[stamp(t), n] for t, n in sorted(groups.items())],
        earlier_first_yes_ranges=[
            [stamp(min(x.first_yes.values())), stamp(max(x.first_yes.values()))]
            for x in (old, middle)
        ],
        roles=roles,
        affected_markets={
            cid: {
                "slug": scope[cid]["slug"],
                "unknown_ns": losses.get(cid, []),
                "unknown_from_ns": still_unknown.get(cid),
            }
            for cid in sorted(losses.keys() | still_unknown.keys())
        },
    )
    if include_markets:
        doc["registered_markets"] = {
            cid: [
                m["role"],
                stamp(first_yes.get(cid)),
                stamp(first_no.get(cid)),
                stamp(current_start.get(cid)),
            ]
            for cid, m in sorted(scope.items())
        }
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--markets",
        action="store_true",
        help="also print every fixed CID and its receive-time bounds",
    )
    print(json.dumps(measure(parser.parse_args().markets), indent=2, sort_keys=True))
