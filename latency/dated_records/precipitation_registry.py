"""Offline November precipitation market registry and exact-value evidence intake."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from heapq import merge
import gzip
import os
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from types import SimpleNamespace

from latency.market_report import gamma_winner, pair
from latency.run import write_json
from .catalog_net import ROOT
from .iem import product_rows

CODE = Path(__file__).resolve().parent
FROZEN = CODE / "catalog-20261201T002203Z.json.gz"
FROZEN_SHA = "b284c515c029ed24825e506d04f55fec2cc0b4482b3a8621f32d7f5798dd0ef5"
PUBLISHED = CODE / "precipitation_inputs_20261201.json.gz"
PRE = "https://www.weather.gov/wrh/climate?wfo="
CITIES = {
    "1283559": ("NYC", "Central Park NY", "in", 2, PRE + "okx", "finalized"),
    "1283558": ("Seattle", "Seattle City Area", "in", 2, PRE + "sew", "finalized"),
    "1283557": (
        "London",
        "Heathrow (London Airport)",
        "mm",
        1,
        "https://www.metoffice.gov.uk/pub/data/weather/uk/climate/stationdata/heathrowdata.txt",
        "first_provisional",
    ),
}
DATA = ROOT / "precipitation-registry"
NUMBER = r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?"


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def digest(data):
    return sha256(data).hexdigest()


def utc(ms):
    return (
        datetime.fromtimestamp(ms / 1000, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def stamp(text):
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("evidence time requires a UTC offset")
    return dt.timestamp()


def baseline():
    raw = FROZEN.read_bytes()
    if digest(raw) != FROZEN_SHA:
        raise ValueError("frozen pre-close catalogue changed")
    return json.loads(gzip.decompress(raw))


def bounds(label, question, city, unit):
    suffix = '"' if unit == "in" else "mm"
    if suffix == "mm" and label.endswith("mm+"):
        label = label[:-3] + "+mm"
    if not label.endswith(suffix):
        raise ValueError("unexpected interval unit")
    label = label[: -len(suffix)]
    numbers = re.findall(NUMBER, label)
    if numbers != re.findall(NUMBER, question) or not question.startswith(
        f"Will {city} have "
    ):
        raise ValueError("market question disagrees with bucket")
    if re.fullmatch("<" + NUMBER, label) and "less than" in question:
        return None, numbers[0]
    if re.fullmatch(NUMBER + "-" + NUMBER, label) and "between" in question:
        return tuple(numbers)
    if (
        re.fullmatch(">" + NUMBER, label)
        and "more than" in question
        or re.fullmatch(NUMBER + r"\+", label)
        and "or more" in question
    ):
        return numbers[0], None
    raise ValueError("unrecognized bucket definition")


def inside(value, row):
    lo, hi = row["lower_inclusive"], row["upper_exclusive"]
    return (lo is None or Decimal(lo) <= value) and (hi is None or value < Decimal(hi))


def read_product_observations(root, cutoff):
    path = root / "iem/evidence.sqlite"
    if not path.exists():
        return {"state": "missing_local_IEM", "latest": {}}
    # Read a consistent SQLite snapshot while the independent observer is writing.
    c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        c.execute("BEGIN")
        r = SimpleNamespace(conn=c)
        rows = [
            x
            for x in product_rows(r)
            if x["november"]
            and x["station_checked"]
            and stamp(x["first_text_seen_utc"]) <= cutoff
        ]
    finally:
        c.close()
    latest = {}
    for row in sorted(rows, key=lambda x: (x["issued_utc"], x["first_text_seen_utc"])):
        latest[row["pil"]] = {
            k: row[k]
            for k in (
                "product_id",
                "pil",
                "station",
                "period",
                "issued_utc",
                "first_text_seen_utc",
                "text_sha256",
                "precip_inches",
                "value_status",
                "correction",
            )
        }
    for row in latest.values():
        text = (root / "iem/products" / (row["text_sha256"] + ".txt")).read_bytes()
        if digest(text) != row["text_sha256"]:
            raise ValueError("IEM publication digest mismatch")
    return {
        "state": "recorded_source_observations",
        "latest": latest,
        "november_counts": dict(sorted(Counter(x["pil"] for x in rows).items())),
    }


def capture(root=ROOT):
    live = json.loads((root / "catalog.json").read_bytes())
    cutoff = live["coverage"]["scan_completed_ms"]
    pages = {}
    for row in (m for m in live["markets"] if m["event_id"] in CITIES):
        path = row["source_request"]
        if path in pages:
            continue
        f = root / "gamma-pages" / (digest(path.encode()) + ".json")
        if not f.is_file():
            continue
        raw = f.read_bytes()
        p = json.loads(raw)
        if p["request"] != path:
            raise ValueError("cache key differs from request")
        receipt = next(
            (
                v
                for v in live["coverage"]["source_requests"]
                if v["request"] == path
                and v["received_ms"] == p["received_ms"]
                and v["response_sha256"] == p["response_sha256"]
                and v["bytes"] == p["bytes"]
            ),
            None,
        )
        if receipt:
            # Retain just the target events; the HTTP digest belongs to the entire original response.
            events = [e for e in p["events"] if str(e["id"]) in CITIES]
            pages[path] = {
                "receipt": receipt,
                "normalized_page_sha256": digest(raw),
                "events": events,
                "selected_events_sha256": digest(canonical(events)),
            }
    return {
        "as_of_utc": utc(cutoff),
        "catalog_coverage": live["coverage"]["state"],
        "catalog_gaps": live["coverage"]["gaps"],
        "frozen_catalog_sha256": FROZEN_SHA,
        "market_observations": [
            {
                k: m.get(k)
                for k in (
                    "market_id",
                    "event_id",
                    "source_request",
                    "observed_ms",
                    "missing_from_latest_scan",
                )
            }
            for m in live["markets"]
            if m["event_id"] in CITIES
        ],
        "pages": pages,
        "iem": read_product_observations(root, cutoff / 1000),
    }


def bin_result(m):
    if m.get("closed") is not True or m.get("umaResolutionStatus") not in (
        None,
        "",
        "resolved",
    ):
        return None
    try:
        sides = m["outcomes"]
        if isinstance(sides, str):
            sides = json.loads(sides)
        if not isinstance(sides, list) or set(sides) != {"Yes", "No"}:
            return None
        prices = pair(m.get("outcomePrices"), sides)
        pays = {side: Decimal(str(v)) for side, v in prices.items()}
        if all(x.is_finite() for x in pays.values()) and set(pays.values()) == {
            Decimal(0),
            Decimal(1),
        }:
            return next(side for side, v in pays.items() if v == 1)
    except (ValueError, TypeError, KeyError, InvalidOperation):
        pass
    return None


def source_for(bundle, eid, mid, binding):
    if not binding or binding.get("missing_from_latest_scan"):
        return None
    page = bundle["pages"].get(binding["source_request"])
    if not page or page["receipt"]["received_ms"] != binding["observed_ms"]:
        return None
    if digest(canonical(page["events"])) != page["selected_events_sha256"]:
        raise ValueError("selected event bytes changed")
    event = next((e for e in page["events"] if str(e["id"]) == eid), None)
    if not event:
        return None
    market = next((m for m in event["markets"] if str(m["id"]) == mid), None)
    if not market:
        return None
    return event, market, page


def check_attestation(note, blob):
    """Validate a reviewed, locally supplied exhibit. No URL is ever fetched by this program."""
    eid = note["event_id"]
    city, station, unit, precision, official, stage = CITIES[eid]
    kind = note["kind"]
    approved = (
        {official}
        if kind == "contract_source_reading"
        else {
            f"https://polymarket.com/event/precipitation-in-{city.lower()}-in-november"
        }
        if kind == "explicit_exchange_settlement"
        else set()
    )
    if (
        note["source_url"] not in approved
        or note["station"] != station
        or note["month"] != "2026-11"
        or note["unit"] != unit
        or note["source_stage"]
        != (stage if kind == "contract_source_reading" else "market_settlement")
        or note["human_verified"] is not True
        or not note["reviewer_role"].strip()
        or not note["locator"].strip()
        or note["artifact_sha256"] != digest(blob)
        or not blob
    ):
        raise ValueError("unverified source, station, period, stage, or exhibit digest")
    t = stamp(note["observed_utc"])
    if t < stamp("2026-12-01T00:00:00Z"):
        raise ValueError("monthly evidence timestamp out of range")
    if note.get("published_utc") and stamp(note["published_utc"]) > t:
        raise ValueError("publication later than observation")
    value = note["value"]
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9]\d*)\.\d{" + str(precision) + "}", value
    ):
        raise ValueError("exact value must have the contractual precision")
    excerpt = note["excerpt"]
    if not re.search(r"(?<![\d.])" + re.escape(value) + r"(?!\d|\.\d)", excerpt):
        raise ValueError("the exact value is absent from the identified source excerpt")
    if note.get("value_role") != "reported_exact_monthly_total":
        raise ValueError("a bracket, threshold or example is not a source measurement")
    # The identified field must be the scalar itself (official table), or an
    # unambiguous numeric declaration including units. A quoted winning range
    # can contain the candidate number at either endpoint.
    field = note["value_field"].strip()
    range_endpoint = re.search(
        r"(?:\d\s*[-–—]\s*"
        + re.escape(value)
        + "|"
        + re.escape(value)
        + r"\s*[-–—]\s*\d)",
        excerpt,
    )
    if (
        field not in excerpt
        or range_endpoint
        or re.search(
            r"(?:\d+(?:\.\d+)?\s*[–—]\s*\d|[<>≤≥]|\bbetween\b|\bor more\b|\bless than\b|\bmore than\b|\be\.g\.)",
            excerpt,
            re.I,
        )
    ):
        raise ValueError("ambiguous measurement or bracket in the quoted evidence")
    if kind == "contract_source_reading":
        if field != value:
            raise ValueError("identify the single numeric cell of the source table")
    else:
        units = (
            r"(?:inches|in\.|in)" if unit == "in" else r"(?:mm|millimetres|millimeters)"
        )
        declaration = (
            r"\b(?:total precipitation|precipitation total|monthly total|total rainfall|monthly rainfall|total)\s*(?:was|is|of|:|=)?\s*"
            + re.escape(value)
            + r"\s*"
            + units
        )
        if not re.fullmatch(declaration, field, re.I) or not re.search(
            r"\b(?:settled|settlement|resolved|resolution)\b", excerpt, re.I
        ):
            raise ValueError(
                "exchange exhibit must explicitly state the settlement and measured monthly total"
            )
    if note["format"] == "text":
        if excerpt not in blob.decode("utf-8"):
            raise ValueError("quoted text absent in the local exhibit")
    elif note["format"] == "visual":
        if not blob.startswith((b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            raise ValueError("unrecognized visual exhibit")
    else:
        raise ValueError("unrecognized exhibit format")
    return digest(canonical(note))


def store_note(note, blob, root=DATA, *, received=None):
    key = check_attestation(note, blob)
    registered = received or utc(round(datetime.now(UTC).timestamp() * 1000))
    if stamp(registered) < stamp(note["observed_utc"]):
        raise ValueError("registration earlier than source observation")
    for folder, name, raw in (
        ("artifacts", digest(blob), blob),
        (
            "notes",
            key + ".json",
            canonical({"note": note, "registered_utc": registered}),
        ),
    ):
        p = root / folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        # Atomic no-clobber publication with an independently named same-directory temporary.

        with NamedTemporaryFile(dir=p.parent) as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(f.name, p)
            except FileExistsError:
                pass
        stored = p.read_bytes()
        if folder == "notes":
            if json.loads(stored)["note"] != note:
                raise ValueError("immutable evidence conflict")
        elif stored != raw:
            raise ValueError("immutable evidence conflict")
    return key


def notes_at(root, cutoff):
    rows = []
    for p in sorted((root / "notes").glob("*.json")):
        record = json.loads(p.read_bytes())
        n = record["note"]
        if stamp(record["registered_utc"]) < stamp(n["observed_utc"]):
            raise ValueError("registration earlier than source observation")
        if max(stamp(n["observed_utc"]), stamp(record["registered_utc"])) > stamp(
            cutoff
        ):
            continue
        if not re.fullmatch("[a-f0-9]{64}", n["artifact_sha256"]):
            raise ValueError("invalid artifact digest")
        blob = (root / "artifacts" / n["artifact_sha256"]).read_bytes()
        key = check_attestation(n, blob)
        if p.stem != key:
            raise ValueError("attestation digest mismatch")
        rows.append(
            {"attestation_sha256": key, "registered_utc": record["registered_utc"], **n}
        )
    return rows


def history_market(bundle, eid, mid, field="history", *, side=None):
    """Use a strictly observed archived version if a market disappears from the current scan."""
    h = bundle.get(field, {}).get(eid, {}).get(mid)
    if side and h:
        h = h[side]
    if not h:
        return None
    if digest(canonical(h["payload"])) != h["selected_payload_sha256"]:
        raise ValueError("historical projection digest differs")
    e, m = h["payload"]
    if str(e["id"]) != eid or str(m["id"]) != mid:
        raise ValueError("history identity changed")
    return e, m, {"receipt": h["receipt"], "origin": "historical_last_seen"}


def capture_history(root, bundle):
    from .settlement_history import versions

    cutoff = round(stamp(bundle["as_of_utc"]) * 1000)
    original = baseline()
    for eid in CITIES:
        frozen = {
            m["market_id"]: m for m in original["markets"] if m["event_id"] == eid
        }
        hist, terminal = {}, {}
        archived = merge(
            versions(root, eid, changes_only=False),
            versions(root, eid, listing=True, changes_only=False),
            key=lambda v: v["received_ms"],
        )
        for version in archived:
            if version["received_ms"] > cutoff:
                break
            e = version["event"]
            event = {k: e.get(k) for k in ("id", "slug", "closed", "archived")}
            extras = {str(m["id"]) for m in e["markets"]} - frozen.keys()
            if extras:
                event["unexpected_market_ids"] = sorted(extras)
            for m in e["markets"]:
                mid = str(m["id"])
                if mid not in frozen:
                    continue
                payload = [event, m]
                observation = {
                    "payload": payload,
                    "selected_payload_sha256": digest(canonical(payload)),
                    "receipt": {
                        k: version[k]
                        for k in ("received_ms", "response_sha256", "state_sha256")
                    }
                    | {"request": version.get("request", f"/events/{eid}")},
                }
                hist[mid] = observation
                side = bin_result(m)
                if (
                    side
                    and m.get("description") == frozen[mid]["rules"]
                    and m.get("question") == frozen[mid]["question"]
                    and m.get("groupItemTitle") == frozen[mid]["group_item_title"]
                    and m.get("umaResolutionStatus") == "resolved"
                    and m.get("acceptingOrders") is False
                ):
                    terminal.setdefault(mid, {})[side] = observation
        bundle.setdefault("history", {})[eid] = hist
        if terminal:
            bundle.setdefault("terminal_history", {})[eid] = terminal


def verified_observation(observation, e, m, leg, contracts):
    ev, raw, page = observation
    rh = leg["rules_sha256"]
    sides = raw["outcomes"]
    sides = json.loads(sides) if isinstance(sides, str) else sides
    matched = pair(raw["clobTokenIds"], sides) == {
        "Yes": leg["yes_token"],
        "No": leg["no_token"],
    }
    if (
        not matched
        or ev["slug"] != e["slug"]
        or raw["conditionId"] != m["condition_id"]
    ):
        raise ValueError("market, event or outcome identity changed")
    current_rule = raw.get("description")
    current_sha = (
        digest(current_rule.encode()) if isinstance(current_rule, str) else None
    )
    if current_sha:
        contracts[current_sha] = current_rule
    if (
        raw.get("groupItemTitle") != m["group_item_title"]
        or raw.get("question") != m["question"]
    ):
        current_sha = None  # changed question or bucket needs a fresh human review
    return {
        **page["receipt"],
        "origin": page.get("origin", "current_catalog"),
        "received_utc": utc(page["receipt"]["received_ms"]),
        "rules_sha256": current_sha,
        "same_contract": current_sha == rh,
        "closed": raw.get("closed"),
        "closed_time": raw.get("closedTime"),
        "event_closed": ev.get("closed"),
        "gamma_active": raw.get("active"),
        "archived": raw.get("archived"),
        "accepting_orders": raw.get("acceptingOrders"),
        "uma_status": raw.get("umaResolutionStatus"),
        "binary_settlement": bin_result(raw),
    }


def confirmed_binary(obs):
    if (
        obs
        and obs["same_contract"]
        and obs["uma_status"] == "resolved"
        and obs["accepting_orders"] is False
    ):
        return obs["binary_settlement"]
    return None


def report(bundle, notes=()):
    original = baseline()
    out = {
        "as_of_utc": bundle["as_of_utc"],
        "frozen_catalog_sha256": FROZEN_SHA,
        "catalog_coverage": bundle["catalog_coverage"],
        "catalog_gaps": bundle["catalog_gaps"],
        "iem": bundle["iem"],
        "events": [],
    }
    current = {
        (m["event_id"], m["market_id"]): m for m in bundle["market_observations"]
    }
    for e in original["events"]:
        eid = e["event_id"]
        if eid not in CITIES:
            continue
        city, station, unit, precision, url, stage = CITIES[eid]
        frozen = [m for m in original["markets"] if m["event_id"] == eid]
        mids = {m["market_id"] for m in frozen}
        unexpected = {mid for event, mid in current if event == eid} - mids
        contracts = {}
        legs = []
        observed = []
        for m in frozen:
            mid = m["market_id"]
            rule = m["rules"]
            rh = digest(rule.encode())
            contracts[rh] = rule
            if station not in rule or url not in rule or "higher" not in rule:
                raise ValueError(
                    "frozen station, source or boundary convention differs"
                )
            lo, hi = bounds(m["group_item_title"], m["question"], city, unit)
            if m["outcomes"] != ["Yes", "No"] or not m["side_binding_valid"]:
                raise ValueError("invalid frozen binary binding")
            leg = {
                k: m[k]
                for k in (
                    "market_id",
                    "condition_id",
                    "slug",
                    "question",
                    "group_item_title",
                )
            }
            leg.update(
                yes_token=m["tokens"][0],
                no_token=m["tokens"][1],
                lower_inclusive=lo,
                upper_exclusive=hi,
                rules_sha256=rh,
                preclose_utc=utc(m["observed_ms"]),
                source_request=m["source_request"],
                preclose_http_sha256=next(
                    r["response_sha256"]
                    for r in original["coverage"]["source_requests"]
                    if r["request"] == m["source_request"]
                    and r["received_ms"] == m["observed_ms"]
                ),
                preclose={
                    "active": m["gamma_active"],
                    "closed": m["closed"],
                    "event_closed": m["event_closed"],
                    "accepting_orders": m["accepting_orders"],
                    "archived": m["archived"],
                },
            )
            current_obs = source_for(bundle, eid, mid, current.get((eid, mid)))
            historical = history_market(bundle, eid, mid)
            available = [obs for obs in (current_obs, historical) if obs]
            latest = max(
                available,
                key=lambda obs: obs[2]["receipt"]["received_ms"],
                default=None,
            )
            leg["latest"] = (
                verified_observation(latest, e, m, leg, contracts) if latest else None
            )
            if latest:
                event = latest[0]
                unexpected.update(
                    str(row["id"])
                    for row in event.get("markets", [])
                    if str(row["id"]) not in mids
                )
                unexpected.update(event.get("unexpected_market_ids", []))
                observed.append(latest[1])
            earlier = []
            for side in bundle.get("terminal_history", {}).get(eid, {}).get(mid, {}):
                archived = history_market(
                    bundle, eid, mid, "terminal_history", side=side
                )
                proof = verified_observation(archived, e, m, leg, contracts)
                if confirmed_binary(proof) == side:
                    earlier.append(proof)
            outcomes = {
                confirmed_binary(proof) for proof in [*earlier, leg["latest"]]
            } - {None}
            if len(outcomes) > 1:
                leg["conflicting_terminal_outcomes"] = sorted(outcomes)
            elif earlier and not confirmed_binary(leg["latest"]):
                leg["previously_confirmed"] = earlier[0]
                obs = leg["latest"]
                if (
                    obs
                    and obs["same_contract"]
                    and obs["uma_status"] == "resolved"
                    and obs["accepting_orders"] is None
                    and obs["binary_settlement"]
                ):
                    if obs["binary_settlement"] == confirmed_binary(earlier[0]):
                        leg["corroborates_previous_settlement"] = True
                    else:
                        leg["terminal_disagreement_without_order_status"] = obs[
                            "binary_settlement"
                        ]
            legs.append(leg)
        legs.sort(key=lambda bucket: Decimal(bucket["lower_inclusive"] or "-1"))
        if (
            legs[0]["lower_inclusive"] is not None
            or legs[-1]["upper_exclusive"] is not None
            or any(
                a["upper_exclusive"] != b["lower_inclusive"]
                for a, b in zip(legs, legs[1:])
            )
        ):
            raise ValueError("frozen ladder partition is incomplete")
        eligible = (
            not unexpected
            and len(observed) == len(legs)
            and all(
                bucket["latest"]["same_contract"]
                and bucket["latest"]["accepting_orders"] is not True
                and (
                    bucket["latest"]["origin"] != "historical_last_seen"
                    or bucket["latest"]["binary_settlement"]
                )
                for bucket in legs
            )
        )
        winning = (
            gamma_winner(
                {"event_id": eid, "slug": e["slug"], "markets": legs},
                {"id": eid, "slug": e["slug"], "markets": observed},
            )
            if eligible
            else None
        )
        payout_conflict = (
            any(
                m.get("conflicting_terminal_outcomes")
                or m.get("terminal_disagreement_without_order_status")
                for m in legs
            )
            or sum(confirmed_binary(m["latest"]) == "Yes" for m in legs) > 1
            or (
                eligible
                and all(m["latest"]["binary_settlement"] is not None for m in legs)
                and sum(m["latest"]["binary_settlement"] == "Yes" for m in legs) != 1
            )
        )
        if payout_conflict:
            winning = None
        leg = next((bucket for bucket in legs if bucket["market_id"] == winning), None)
        relevant = [
            n
            for n in notes
            if n["event_id"] == eid
            and stamp(n["observed_utc"]) <= stamp(bundle["as_of_utc"])
        ]
        explicit = {
            n["value"] for n in relevant if n["kind"] == "explicit_exchange_settlement"
        }
        official = {
            n["value"] for n in relevant if n["kind"] == "contract_source_reading"
        }
        exact = None
        state = "inconsistent_terminal_outcomes" if payout_conflict else "unknown"
        if (explicit or official) and not payout_conflict:
            if len(explicit | official) > 1:
                state = "conflicting_numeric_evidence"
            elif not leg:
                state = "awaiting_closed_binary_ladder"
            elif not inside(Decimal(next(iter(explicit | official))), leg):
                state = "value_conflicts_with_closed_bucket"
            elif explicit:
                exact = next(iter(explicit))
                state = "exact_settlement_attested"
            else:
                state = "official_reading_consistent_with_bucket"
        out["events"].append(
            {
                "city": city,
                "event_id": eid,
                "event_slug": e["slug"],
                "month": "2026-11",
                "station": station,
                "source_url": url,
                "publication_required": stage,
                "unit": unit,
                "precision": precision,
                "rules_by_sha256": contracts,
                "unexpected_market_ids": sorted(unexpected),
                "markets": legs,
                "winning_interval_market_id": winning,
                "official_readings": sorted(official),
                "exact_settlement_value": exact,
                "exact_value_status": state,
                "numeric_source_exhibits": relevant,
            }
        )
    return out


def panel_summary(doc, *, include_market_outcomes=False):
    events = doc["events"]
    result = {
        "as_of_utc": doc["as_of_utc"],
        "observed_ladders": sum(all(m["latest"] for m in e["markets"]) for e in events),
        "rule_markets": sum(len(e["markets"]) for e in events),
        "closed_winning_ladders": sum(
            e["winning_interval_market_id"] is not None for e in events
        ),
        "exact_values_confirmed": sum(
            e["exact_settlement_value"] is not None for e in events
        ),
        "official_readings_without_confirmed_value": sum(
            bool(e["official_readings"]) and e["exact_settlement_value"] is None
            for e in events
        ),
        "conflicts": sum(
            e["exact_value_status"]
            in (
                "value_conflicts_with_closed_bucket",
                "conflicting_numeric_evidence",
                "inconsistent_terminal_outcomes",
            )
            or bool(e["unexpected_market_ids"])
            or any(
                m["latest"] and not m["latest"]["same_contract"] for m in e["markets"]
            )
            for e in events
        ),
    }
    if include_market_outcomes:
        cities = {}
        for event in events:
            counts = Counter()
            previously = 0
            for m in event["markets"]:
                if m.get("conflicting_terminal_outcomes") or m.get(
                    "terminal_disagreement_without_order_status"
                ):
                    continue
                if m.get("corroborates_previous_settlement"):
                    counts[confirmed_binary(m["previously_confirmed"])] += 1
                else:
                    counts[confirmed_binary(m["latest"])] += 1
                    previously += bool(m.get("previously_confirmed"))
            cities[event["city"]] = dict(
                yes=counts["Yes"],
                no=counts["No"],
                total=len(event["markets"]),
                earlier_only=previously,
            )
        result["bucket_outcomes"] = cities
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="op", required=True)
    q = sub.add_parser("report")
    q.add_argument("--inputs", type=Path, default=PUBLISHED)
    q.add_argument(
        "--live", action="store_true", help="read existing local Gamma and IEM files"
    )
    q.add_argument(
        "--capture-inputs",
        type=Path,
        help="write immutable reproducible local input bundle",
    )
    q.add_argument("--output", type=Path)
    q.add_argument(
        "--panel", action="store_true", help="atomically update the live panel summary"
    )
    q.add_argument("--evidence-dir", type=Path, default=DATA)
    n = sub.add_parser("register")
    n.add_argument("note", type=Path)
    n.add_argument("artifact", type=Path)
    n.add_argument("--evidence-dir", type=Path, default=DATA)
    a = p.parse_args()
    if a.op == "register":
        print(
            store_note(
                json.loads(a.note.read_bytes()), a.artifact.read_bytes(), a.evidence_dir
            )
        )
        return
    if a.panel and not a.live:
        p.error("--panel requires --live")
    if a.live:
        b = capture()
        if a.panel:
            # Preserve evidence already present on disk, including a listing received before this version shipped.
            from .settlement_history import record_precipitation_list

            for page in b["pages"].values():
                record_precipitation_list(
                    ROOT, {**page["receipt"], "events": page["events"]}
                )
        capture_history(ROOT, b)
        b["numeric_sources"] = notes_at(a.evidence_dir, b["as_of_utc"])
    else:
        b = json.loads(gzip.decompress(a.inputs.read_bytes()))
    if a.capture_inputs:
        data = gzip.compress(canonical(b), mtime=0)
        if a.capture_inputs.exists():
            if gzip.decompress(a.capture_inputs.read_bytes()) != canonical(b):
                raise ValueError("snapshot already exists")
        else:
            with a.capture_inputs.open("xb") as f:
                f.write(data)
    r = report(b, b.get("numeric_sources", []))
    if a.panel:
        write_json(
            ROOT / "precipitation-review.json",
            panel_summary(r, include_market_outcomes=True),
        )
    if a.output:
        write_json(a.output, json.loads(canonical(r)))
    else:
        print(
            json.dumps(
                panel_summary(r, include_market_outcomes=True) if a.panel else r,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
