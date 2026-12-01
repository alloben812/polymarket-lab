"""Compare the first five NYC NO settlements against prior CLI labels and retained books."""

from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path

from .annual_coverage import stamp
from .annual_signals import universe
from .precipitation_registry import canonical, panel_summary, report
from .recorder import entries, replay
from .seattle_cli_window import ROOT, selected

HERE = Path(__file__).parent
BEFORE = HERE / "seattle-clm-gamma-1139.json.gz"
AFTER = HERE / "nyc-five-closures-inputs-1209.json.gz"
CLI = HERE / "precipitation_window_20261201.json"
PARTS = ("01796126400011580000", "01796126700014767000", "01796127002109202000")
HOME = ROOT / "recorder"


def ns_iso(text):
    delta = datetime.fromisoformat(text) - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86400 + delta.seconds) * 10**9 + delta.microseconds * 1000


def books(leg, t):
    row = replay(HOME, leg["no_token"], t)
    if row["state"] != "observed":
        return selected(row, "state", "reason")
    if not row["mirror"]:
        raise ValueError("unexpected canonical token")
    direct = row["direct_mirror_top"]
    return dict(
        canonical_last_ns=row["book_updated_ns"],
        no_from_yes={k: (row[k] or [None])[0] for k in ("asks", "bids")},
        last_direct_no=None
        if direct is None
        else selected(
            direct,
            "received_ns",
            "venue_ms",
            "ask",
            "bid",
            "matches_derived_top_and_sizes",
        ),
    )


def measure():
    before_raw = gzip.decompress(BEFORE.read_bytes())
    before = json.loads(before_raw)
    bundle = json.loads(gzip.decompress(AFTER.read_bytes()))
    (page,) = bundle["pages"].values()
    if (
        sha256(canonical(page["events"])).hexdigest() != page["selected_events_sha256"]
        or page["normalized_page_sha256"]
        != "24e54e0711e4468b158803f7091787a9cfa47d0a5ebbf9603b609a4696b9d243"
    ):
        raise ValueError("archived catalogue page or selected events changed")
    registry = report(bundle, bundle["numeric_sources"])
    nyc = next(e for e in registry["events"] if e["city"] == "NYC")
    old = next(e for e in before["events"] if str(e["id"]) == nyc["event_id"])
    old_cid = {m["conditionId"]: m for m in old["markets"]}
    cli = {m["condition_id"]: m for m in json.loads(CLI.read_bytes())["markets"]}
    after = {m["condition_id"]: m for m in nyc["markets"]}
    if old_cid.keys() != after.keys() or after.keys() != cli.keys():
        raise ValueError("six-market identities changed")
    rows = {}
    for cid, m in after.items():
        a = m["latest"]
        b = old_cid[cid]
        r = cli[cid]["cli_label"]
        if (
            not a["same_contract"]
            or b["closed"]
            or b["umaResolutionStatus"] != "proposed"
            or json.loads(b["clobTokenIds"]) != [m["yes_token"], m["no_token"]]
        ):
            raise ValueError("preceding rules, outcome binding or status differs")
        rows[m["group_item_title"]] = dict(
            cid=cid,
            market_id=m["market_id"],
            before_status=b["umaResolutionStatus"],
            **selected(
                a,
                "closed",
                "closed_time",
                "accepting_orders",
                "uma_status",
                "binary_settlement",
            ),
            cli_dead=r["dead_known_on_mac"],
            threshold=r.get("threshold_inches"),
            first_qualifying_issue=r.get("first_qualifying_issuance"),
            first_local_receipt=r.get("first_local_receipt_utc"),
        )
    upper = next(m for m in after.values() if m["upper_exclusive"] is None)
    (open_m,) = [m for m in after.values() if not m["latest"]["closed"]]
    near_close = ns_iso(upper["latest"]["closed_time"]) - 1
    segments = {}
    prev = None
    last_session = None
    for n in PARTS:
        path = HOME / "segments" / (n + ".jsonl.zst")
        hdr = next(entries(path))[3]
        u = universe(HOME, hdr)
        memberships = {
            m["condition_id"] for m in u.markets if m["family"] == "precip_nyc"
        }
        if memberships != (set(after) if n != PARTS[-1] else {open_m["condition_id"]}):
            raise ValueError("unexpected NYC subscription")
        last = next(r for r in entries(path) if r[0] == "end")
        if n == PARTS[-1]:
            first = next(
                t for k, t, _, r in entries(path) if k in ("frame", "heartbeat")
            )
            gap = [prev, first]
            if hdr["session"] == last_session:
                raise ValueError("new connection absent")
        prev = last[3]["confirmed_ns"]
        last_session = hdr["session"]
        segments[path.name] = dict(
            sha256=sha256(path.read_bytes()).hexdigest(),
            nyc_count=len(memberships),
            footer=last[3]["reason"],
        )
    receiving = page["receipt"]["received_ms"] * 10**6
    ticks = dict(
        before_upper_close=near_close,
        gamma_received=receiving,
        first_after_subscription=gap[1],
        next_minute=ns_iso("2026-12-01T12:11:00+00:00"),
    )
    marks = {}
    for name, t in ticks.items():
        yes = replay(HOME, open_m["yes_token"], t)
        if yes["state"] != "observed" or yes["mirror"]:
            raise ValueError("missing direct remaining YES book")
        marks[name] = dict(
            received_utc=stamp(t),
            upper=books(upper, t),
            remaining_direct_yes={k: (yes[k] or [None])[0] for k in ("asks", "bids")},
        )
    earlier = cli[upper["condition_id"]]["books"]["no"]["at"]["mac_first_text"][
        "strictly_after"
    ]
    return dict(
        provenance={
            p.name: sha256(p.read_bytes()).hexdigest() for p in (CLI, BEFORE, AFTER)
        },
        gamma_before=dict(
            ms=before["received_ms"],
            response_sha256=before["response_sha256"],
            normalized_sha256=sha256(before_raw).hexdigest(),
        ),
        gamma_after=dict(
            **page["receipt"],
            normalized_sha256=page["normalized_page_sha256"],
            selected_event_set_sha256=page["selected_events_sha256"],
        ),
        family_and_panel=panel_summary(registry),
        nyc_family=dict(
            registered=len(rows),
            closed=sum(m["closed"] for m in rows.values()),
            accepting=sum(m["accepting_orders"] for m in rows.values()),
        ),
        winning_interval=nyc["winning_interval_market_id"],
        exact=nyc["exact_settlement_value"],
        nyc_clm_count=bundle["iem"]["november_counts"].get("CLMNYC", 0),
        markets=rows,
        prior_upper_no_offer=selected(
            earlier,
            "received_utc",
            "best_ask",
            "best_ask_shares",
            "book_sha256",
            "minute_sha256",
        ),
        segments=segments,
        market_data_gap_ns=gap,
        book_checks=marks,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2, ensure_ascii=False))
