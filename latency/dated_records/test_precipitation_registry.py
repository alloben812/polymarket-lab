from hashlib import sha256
import gzip
import json

import pytest
from . import precipitation_registry as reg


def fixture():
    return json.loads(gzip.decompress(reg.PUBLISHED.read_bytes()))


def city(report, eid="1283559"):
    return next(e for e in report["events"] if e["event_id"] == eid)


def settle(bundle, chosen="6422710"):
    for p in bundle["pages"].values():
        for e in p["events"]:
            if str(e["id"]) != "1283559":
                continue
            for m in e["markets"]:
                m.update(
                    closed=True,
                    active=False,
                    acceptingOrders=False,
                    umaResolutionStatus="resolved",
                    outcomePrices=json.dumps(
                        ["1", "0"] if str(m["id"]) == chosen else ["0", "1"]
                    ),
                )
            p["selected_events_sha256"] = reg.digest(reg.canonical(p["events"]))
            return p, e


def note(kind, value):
    field = (
        value
        if kind == "contract_source_reading"
        else f"monthly total was {value} inches"
    )
    excerpt = (
        f"November 2026 Precipitation: {field}"
        if kind == "contract_source_reading"
        else f"November settlement: {field}."
    )
    blob = excerpt.encode()
    n = dict(
        event_id="1283559",
        kind=kind,
        source_url=reg.CITIES["1283559"][4]
        if kind == "contract_source_reading"
        else "https://polymarket.com/event/precipitation-in-nyc-in-november",
        station="Central Park NY",
        month="2026-11",
        unit="in",
        source_stage="finalized"
        if kind == "contract_source_reading"
        else "market_settlement",
        human_verified=True,
        reviewer_role="test",
        locator="selected month, precipitation column",
        artifact_sha256=reg.digest(blob),
        observed_utc="2026-12-01T01:00:00Z",
        published_utc=None,
        format="text",
        value=value,
        excerpt=excerpt,
        value_role="reported_exact_monthly_total",
        value_field=field,
    )
    return n, blob


def test_published_report_and_preclose_identities():
    b = fixture()
    result = reg.report(b)
    saved = json.loads((reg.CODE / "precipitation_registry_20261201.json").read_bytes())
    assert result == saved
    assert sorted(len(e["markets"]) for e in result["events"]) == [6, 7, 7]
    legs = [bucket for e in result["events"] for bucket in e["markets"]]
    assert all(
        bucket["latest"]["closed"] is False
        and bucket["latest"]["accepting_orders"] is True
        for bucket in legs
    )
    assert (
        len(
            {bucket["yes_token"] for bucket in legs}
            | {bucket["no_token"] for bucket in legs}
        )
        == 40
    )
    assert all(
        e["winning_interval_market_id"] is None and e["exact_settlement_value"] is None
        for e in result["events"]
    )
    for e in result["events"]:
        for leg in e["markets"]:
            assert (
                sha256(e["rules_by_sha256"][leg["rules_sha256"]].encode()).hexdigest()
                == leg["rules_sha256"]
            )
    nyc = city(result)
    assert reg.inside(reg.Decimal("5.75"), nyc["markets"][-1]) and not reg.inside(
        reg.Decimal("5.75"), nyc["markets"][-2]
    )
    assert result["iem"]["latest"]["CLINYC"]["precip_inches"] == "5.70"


def test_resolved_bracket_without_explicit_source_has_no_exact_value():
    b = fixture()
    p, e = settle(b)
    r = city(reg.report(b))
    assert (
        r["winning_interval_market_id"] == "6422710"
        and r["exact_settlement_value"] is None
    )
    m = e["markets"][0]
    m["outcomePrices"] = '["0.00001","0.99999"]'
    p["selected_events_sha256"] = reg.digest(reg.canonical(p["events"]))
    assert city(reg.report(b))["winning_interval_market_id"] is None
    m["outcomePrices"] = None
    p["selected_events_sha256"] = reg.digest(reg.canonical(p["events"]))
    assert city(reg.report(b))["winning_interval_market_id"] is None
    m["outcomePrices"] = '["0","1"]'
    m["umaResolutionStatus"] = "disputed"
    p["selected_events_sha256"] = reg.digest(reg.canonical(p["events"]))
    assert city(reg.report(b))["winning_interval_market_id"] is None


def test_exact_needs_explicit_reading_agreement_and_closed_consistent_bucket(tmp_path):
    b = fixture()
    n, raw = note("contract_source_reading", "5.75")
    k = reg.store_note(n, raw, tmp_path, received="2026-12-01T01:01:00Z")
    assert reg.store_note(n, raw, tmp_path, received="2026-12-01T01:01:00Z") == k
    assert not reg.notes_at(tmp_path, "2026-12-01T00:59Z")
    assert not reg.notes_at(tmp_path, "2026-12-01T01:00:59Z")

    def get():
        return city(reg.report(b, reg.notes_at(tmp_path, b["as_of_utc"])))

    assert get()["exact_value_status"] == "awaiting_closed_binary_ladder"
    settle(b)
    assert (
        get()["exact_value_status"] == "official_reading_consistent_with_bucket"
        and get()["exact_settlement_value"] is None
    )
    n, raw = note("explicit_exchange_settlement", "5.75")
    reg.store_note(n, raw, tmp_path, received="2026-12-01T01:01:00Z")
    assert get()["exact_settlement_value"] == "5.75"
    n, raw = note("explicit_exchange_settlement", "5.76")
    reg.store_note(n, raw, tmp_path, received="2026-12-01T01:01:00Z")
    assert (
        get()["exact_value_status"] == "conflicting_numeric_evidence"
        and get()["exact_settlement_value"] is None
    )


def test_true_numeric_outside_closed_bracket_is_an_explicit_mismatch(tmp_path):
    b = fixture()
    settle(b)
    n, raw = note("explicit_exchange_settlement", "5.74")
    reg.store_note(n, raw, tmp_path, received="2026-12-01T01:01:00Z")
    v = city(reg.report(b, reg.notes_at(tmp_path, b["as_of_utc"])))
    assert (
        v["exact_settlement_value"] is None
        and v["exact_value_status"] == "value_conflicts_with_closed_bucket"
    )


@pytest.mark.parametrize(
    "bad", ["station", "precision", "range", "source", "digest", "no_exact_declaration"]
)
def test_fail_closed_on_numeric_claims(bad):
    n, raw = note("explicit_exchange_settlement", "5.75")
    if bad == "station":
        n["station"] = "Seattle-Tacoma"
    elif bad == "precision":
        n["value"] = "5.7"
    elif bad == "source":
        n["source_url"] = "https://example.org/clarification"
    elif bad == "digest":
        raw = b"modified"
    else:
        n["excerpt"] = n["value_field"] = (
            "Resolved to 4.25-5.75 inches"
            if bad == "range"
            else "The market resolved at YES"
        )
        raw = n["excerpt"].encode()
        n["artifact_sha256"] = reg.digest(raw)
    with pytest.raises(ValueError):
        reg.check_attestation(n, raw)


def test_contract_change_and_missing_market_do_not_silently_qualify():
    b = fixture()
    page, event = settle(b)
    event["markets"][0]["description"] += " Change."
    page["selected_events_sha256"] = reg.digest(reg.canonical(page["events"]))
    assert city(reg.report(b))["winning_interval_market_id"] is None
    b = fixture()
    page, event = settle(b)
    binding = next(r for r in b["market_observations"] if r["event_id"] == "1283559")
    binding["missing_from_latest_scan"] = True
    assert city(reg.report(b))["winning_interval_market_id"] is None
    # Resolved, independently verified source is usable if a closed leg vanishes later.
    m = next(x for x in event["markets"] if str(x["id"]) == binding["market_id"])
    payload = [{"id": event["id"], "slug": event["slug"], "closed": True}, m]
    b["history"] = {
        "1283559": {
            str(m["id"]): dict(
                payload=payload,
                selected_payload_sha256=reg.digest(reg.canonical(payload)),
                receipt=page["receipt"],
            )
        }
    }
    r = city(reg.report(b))
    assert r["winning_interval_market_id"] == "6422710"
    assert (
        next(bucket for bucket in r["markets"] if bucket["market_id"] == str(m["id"]))[
            "latest"
        ]["origin"]
        == "historical_last_seen"
    )


def test_payload_tampering_fails():
    b = fixture()
    p = next(iter(b["pages"].values()))
    p["events"][0]["slug"] = "swapped"
    with pytest.raises(ValueError, match="bytes changed"):
        reg.report(b)


def test_panel_is_explicit_and_counts_measured_ladders(tmp_path, monkeypatch):
    b = fixture()
    monkeypatch.setattr(reg, "ROOT", tmp_path)
    monkeypatch.setattr(reg, "capture", lambda: b)
    monkeypatch.setattr("sys.argv", ["reg", "report", "--panel"])
    with pytest.raises(SystemExit):
        reg.main()
    assert not (tmp_path / "precipitation-review.json").exists()
    monkeypatch.setattr(
        "sys.argv",
        ["reg", "report", "--live", "--panel", "--evidence-dir", str(tmp_path / "e")],
    )
    reg.main()
    p = json.loads((tmp_path / "precipitation-review.json").read_bytes())
    assert p == dict(
        as_of_utc=b["as_of_utc"],
        observed_ladders=3,
        rule_markets=20,
        closed_winning_ladders=0,
        exact_values_confirmed=0,
        official_readings_without_confirmed_value=0,
        conflicts=0,
    )


def test_two_yes_terminal_legs_are_a_reported_conflict():
    b = fixture()
    page, event = settle(b)
    first = next(m for m in event["markets"] if m["outcomePrices"] == '["0", "1"]')
    first["outcomePrices"] = '["1","0"]'
    page["selected_events_sha256"] = reg.digest(reg.canonical(page["events"]))
    result = reg.report(b)
    assert city(result)["exact_value_status"] == "inconsistent_terminal_outcomes"
    assert reg.panel_summary(result)["conflicts"] == 1
