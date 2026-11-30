"""Keep every observed rule snapshot. Bind formal decisions to the registered day zero."""

import json
from pathlib import Path

DAY = 86400000
VERSION = "1.3.1"
# Journal 2037Z closed these ticket cohorts. BTC observations still feed C-11.
CLOSED_TICKET_LEADS = frozenset({1, 2})


def snapshot(m):
    return dict(
        lead=m["lead"],
        market=m["condition_id"],
        slug=m["slug"],
        tags=m["tags"],
        outcomes=list(m["tokens"]),
        asset=m["asset"],
        end_ms=m["end_ms"],
        event_id=m["cluster"] if m["lead"] == 2 else None,
        duration_s=(m["end_ms"] - m["start_ms"]) // 1000,
        daily_updown_series=m["lead"] == 3 and set(m["tokens"]) == {"Up", "Down"},
        **m["rules"],
    )


class RuleGate:
    def __init__(self, directory: Path, emit):
        self.state_path = directory / "formal-rules.json"
        self.state = (
            json.loads(self.state_path.read_text())
            if self.state_path.exists()
            else {"classes": {}, "paused": {}}
        )
        self.emit = emit
        self.registration = directory / "registration.json"

    def dates(self, lead):
        if not self.registration.exists():
            return {}
        d = json.loads(self.registration.read_text()).get(str(lead), {})
        if not all(
            type(d.get(k)) is int and d[k] > 0
            for k in ("approved_ms", "registered_ms", "day0_ms")
        ):
            return {}
        if d["day0_ms"] % DAY or d["day0_ms"] <= max(
            d["approved_ms"], d["registered_ms"]
        ):
            raise ValueError("invalid registration date")
        return d

    def check(self, m, now):
        r = snapshot(m)
        self.emit("market_rules", now, **r)
        d = self.dates(m["lead"])
        # Preliminary observations never establish a class baseline for the verdict.
        if not d or now < d["day0_ms"]:
            return
        lead = str(m["lead"])
        rules = r["feeSchedule"] or {}
        cls = (
            "btc-5m"
            if lead == "1"
            else "mentions"
            if lead == "2"
            else "daily-updown"
            if r["daily_updown_series"]
            else "multi-strikes"
            if "multi-strikes" in r["tags"]
            else "hit-price"
        )
        key = f"{lead}/{cls}"
        current = {k: r[k] for k in ("secondsDelay", "feeType")}
        current.update(
            {
                "feeSchedule." + k: rules.get(k)
                for k in ("rate", "exponent", "takerOnly")
            }
        )
        if lead == "3":
            current["duration_s"] = r["duration_s"]
        elif lead == "2":
            current.update(
                mention_markets="mention-markets" in r["tags"],
                binary=set(r["outcomes"]) == {"Yes", "No"},
            )
        else:
            current.update(
                duration_s=r["duration_s"],
                slug_pattern=m["slug"].startswith("btc-updown-5m-"),
            )
        before = self.state["classes"].get(key)
        previous = None if before is None else dict(before)
        changed_source = False
        if lead == "3":
            asset = r["asset"]
            source = r["resolutionSource"]
            if previous is not None and "resolutionSource" in previous:
                # An old class-level baseline cannot identify which asset it described.
                self.state["paused"][lead] = "unversioned_source_baseline"
                previous.pop("resolutionSource")
                changed_source = True
            sources = self.state.setdefault("sources", {}).setdefault(key, {})
            if not asset or not source:
                self.state["paused"][lead] = "missing_asset_or_resolution_source"
                changed_source = True
            elif sources.get(asset) != source:
                if asset in sources:
                    self.state["paused"][lead] = "rule_change"
                    self.emit(
                        "rule_change",
                        now,
                        lead=int(lead),
                        market=m["condition_id"],
                        field="resolutionSource",
                        old=sources[asset],
                        new=source,
                    )
                sources[asset] = source
                changed_source = True
        if previous == current and not changed_source and m["eligible"]:
            return
        if previous is None:
            if now // DAY != d["day0_ms"] // DAY:
                self.state["paused"][lead] = "missing_initial_class"
        elif previous != current:
            self.state["paused"][lead] = "rule_change"
            for k, v in current.items():
                if v != previous.get(k):
                    self.emit(
                        "rule_change",
                        now,
                        lead=int(lead),
                        market=m["condition_id"],
                        field=k,
                        old=previous.get(k),
                        new=v,
                    )
        self.state["classes"][key] = current
        if not m["eligible"]:
            self.state["paused"][lead] = "ineligible_initial_rules"
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        tmp.replace(self.state_path)

    def allowed(self, lead):
        return lead not in CLOSED_TICKET_LEADS and str(lead) not in self.state["paused"]
