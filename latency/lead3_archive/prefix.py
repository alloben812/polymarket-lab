"""Certify the ordered archive cohort using the existing day, Gamma and decision receipts."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
import json
import re

from .catalog import FIRST, LAST, TAGS
from .scoring import END, ENTRY

HOUR = 3_600_000
HASH = re.compile(r"[0-9a-f]{64}")


def cutoff(result):
    if result["ordered_stop_ms"] is not None:
        loss = result["losing_tickets"][-1]
        return result["ordered_stop_ms"], loss["market"]
    if result["volume_met"]:
        return result["sample_end_ms"], result["sample_cutoff_market"]
    return None


def hour_label(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%dT%H")


def valid_bounds(bounds):
    if not isinstance(bounds, dict):
        return False
    edges = bounds.get("listings")
    if not isinstance(edges, list) or len(edges) != 2:
        return False
    for edge, day in zip(edges, (FIRST, LAST), strict=True):
        if (
            not isinstance(edge, dict)
            or edge.get("day") != str(day)
            or not HASH.fullmatch(edge.get("listing_sha256") or "")
        ):
            return False
        hours = edge.get("hours")
        if (
            not isinstance(hours, list)
            or not hours
            or any(type(h) is not int or not 0 <= h < 24 for h in hours)
            or sorted(set(hours)) != hours
        ):
            return False
    return (
        bounds.get("start_ms") == day_ms(FIRST) + edges[0]["hours"][0] * HOUR
        and bounds.get("end_ms") == day_ms(LAST) + (edges[1]["hours"][-1] + 1) * HOUR
    )


def day_ms(day):
    return int(
        datetime.combine(day, datetime.min.time(), tzinfo=UTC).timestamp() * 1000
    )


class Evidence:
    def __init__(self, key, shift, bounds):
        self.key = key
        self.shift = shift
        self.bounds = bounds
        self.failures = Counter()
        self.examples = defaultdict(list)
        self.bbo = Counter()
        self.delayed = 0
        self.markets = 0
        self.polls = 0
        self.hidden_triggers_in_prefix = 0
        self.hidden_triggers_unlocalised = 0
        self.archive_hours = set()

    def fail(self, reason, detail):
        self.failures[reason] += 1
        if len(self.examples[reason]) < 4:
            self.examples[reason].append(str(detail))

    def gamma_day(self, db, day):
        label = day.isoformat()
        done = db.execute("select done from days where day=?", (label,)).fetchone()
        if done is None or done[0] != 1:
            self.fail("gamma_day_not_closed", label)
            return
        chained = defaultdict(dict)
        for tag, closed, cursor, nxt, digest in db.execute(
            "select tag,closed,cursor,next,sha from pages where day=?", (label,)
        ):
            chained[tag, closed][cursor] = (nxt, digest)
        for tag in TAGS:
            for closed in (0, 1):
                pages = chained[tag, closed]
                seen = set()
                cursor = ""
                while cursor not in seen and cursor in pages:
                    seen.add(cursor)
                    nxt, digest = pages[cursor]
                    if not HASH.fullmatch(digest or ""):
                        break
                    if nxt == "" and len(seen) == len(pages):
                        break
                    cursor = nxt
                else:
                    self.fail(
                        "incomplete_gamma_cursor_chain",
                        f"{label} {tag} closed={closed}",
                    )
                    continue
                if not (
                    pages[cursor][0] == ""
                    and len(seen) == len(pages)
                    and HASH.fullmatch(pages[cursor][1] or "")
                ):
                    self.fail(
                        "incomplete_gamma_cursor_chain",
                        f"{label} {tag} closed={closed}",
                    )

    def relevant(self, m):
        start = m["end_ms"] - HOUR
        first = ((start - self.shift * 1000 + 4999) // 5000) * 5000 + self.shift * 1000
        cid = m["condition_id"]
        close = m["close_ms"]
        if (
            (first, cid) > self.key
            or start < self.bounds["start_ms"]
            or (close is not None and (close <= first or close > END))
        ):
            return False
        if close is None or close > self.bounds["end_ms"]:
            self.fail("unsealed_market_window", cid)
            return False
        return True

    def hidden_triggers(self, grid, cid):
        # An unmeasured FAK is stored as an undifferentiated unmeasured poll.
        # Per-market calibration counters retain all original triggers. Subtract
        # the individually labelled ones; assign the residual only if its side
        # of this exact chronological boundary is provable.
        raw = grid.get("bbo")
        if not isinstance(raw, dict) or any(
            k not in {"matched", "mismatch", "missing"} or type(v) is not int or v < 0
            for k, v in raw.items()
        ):
            self.fail("absent_market_trigger_counters", cid)
            return
        residual = Counter(raw)
        before = after = 0
        for record in grid["rows"]:
            if isinstance(record, dict):
                if record["status"] in ENTRY and "bbo_match" in record:
                    v = record["bbo_match"]
                    residual[
                        "matched"
                        if v is True
                        else "mismatch"
                        if v is False
                        else "missing"
                    ] -= 1
                if record["status"] != "unmeasured":
                    continue
                td = record["t_d"]
                count = 1
            else:
                td, state, count = record
                if state != "unmeasured":
                    continue
            boundary = self.key[0] - (cid > self.key[1])
            in_prefix = max(0, min(count, (boundary - td) // 5000 + 1))
            before += in_prefix
            after += count - in_prefix
        total = sum(residual.values())
        if any(v < 0 for v in residual.values()) or total > before + after:
            self.fail("market_trigger_counters_disagree", cid)
            return
        if total and before and after:
            self.hidden_triggers_unlocalised += total
            self.fail("unlocated_unmeasured_triggers", cid)
        elif total and before:
            self.bbo.update(residual)
            self.hidden_triggers_in_prefix += total

    def market(self, item, current, manifest, entries):
        m = item["market"]
        cid = m["condition_id"]
        self.markets += 1
        if any(
            m.get(k) != current.get(k)
            for k in (
                "end_ms",
                "close_ms",
                "tokens",
                "outcomes",
                "winner",
                "min_size",
                "cluster",
                "asset",
                "slug",
            )
        ):
            self.fail("gamma_market_changed", cid)
        if (
            not item.get("canonical")
            or item["canonical"] not in m["tokens"]
            or not item.get("rows_read")
        ):
            self.fail("missing_archive_book_or_pair", cid)
        opening = item.get("opening_evidence")
        if not isinstance(opening, dict) or opening.get("conflict", 0):
            # Individual opening conflicts are not time-stamped in these receipts.
            self.fail("unlocated_opening_conflict_or_evidence_missing", cid)
        self.hidden_triggers(item["grids"][self.shift], cid)
        last = None
        retry = False
        terminal = False
        first_poll = (
            (m["end_ms"] - HOUR - self.shift * 1000 + 4999) // 5000
        ) * 5000 + self.shift * 1000
        filled = None
        last_fill_target = 0
        for row in entries(item, self.shift):
            key = (row["t_d"], cid)
            if key > self.key:
                break
            if row["t_d"] != (first_poll if last is None else last + 5000) or terminal:
                self.fail("poll_hole_or_after_terminal", cid)
            last = row["t_d"]
            self.polls += 1
            if (
                last % 5000 != self.shift * 1000
                or not m["end_ms"] - HOUR <= last < m["close_ms"]
            ):
                self.fail("poll_outside_rule", cid)
            state = row["status"]
            if state not in ENTRY | {
                "not_by_book",
                "not_by_price",
                "unavailable_midpoint",
                "insufficient_size",
            }:
                self.fail("unmeasured_or_unknown_poll", f"{cid} {last} {state}")
            if state == "not_by_price" and retry:
                terminal = True
            if state not in ENTRY:
                continue
            retry = state in {"missed", "below_min"}
            terminal = state == "filled"
            last_fill_target = max(last_fill_target, last + 2000)
            if "bbo_match" not in row or not (
                row["bbo_match"] is None or type(row["bbo_match"]) is bool
            ):
                self.fail("missing_trigger_calibration_evidence", cid)
            gate = row.get("bbo_match")
            self.bbo[
                "matched"
                if gate is True
                else "mismatch"
                if gate is False
                else "missing"
            ] += 1
            if state == "filled":
                filled = last
                winner = m.get("winner")
                if (
                    row.get("token") not in m["tokens"]
                    or winner not in m["outcomes"]
                    or type(row.get("won")) is not bool
                ):
                    self.fail("unresolved_or_unmapped_fill", cid)
                elif row["won"] != (
                    m["outcomes"][m["tokens"].index(row["token"])] == winner
                ):
                    self.fail("outcome_conflicts_with_gamma", cid)
                if m["close_ms"] > self.key[0]:
                    self.delayed += 1
        if last is None:
            self.fail("no_timestamped_poll_evidence", cid)
        elif (
            not terminal
            and last + 5000 < m["close_ms"]
            and (last + 5000, cid) <= self.key
        ):
            # The reduced tape does not timestamp an early market_resolved stop.
            self.fail("unexplained_end_of_poll_grid", cid)
        begin = max(((m["end_ms"] - HOUR) // HOUR - 1) * HOUR, self.bounds["start_ms"])
        # The trigger uses data at t_d and any pending FAK needs its own t_d+2s.
        # A terminal fill is the last observation required for this market.
        need_through = (
            filled + 2000 if filled is not None else max(self.key[0], last_fill_target)
        )
        end = min(m["close_ms"] - 1, need_through)
        for t in range((begin // HOUR) * HOUR, end + 1, HOUR):
            label = hour_label(t)
            self.archive_hours.add(label)
            record = manifest.get(label)
            if label in item.get("missing_hours", []) or not record:
                self.fail("missing_archive_hour", f"{label} {cid}")
            elif not (
                record.get("generation")
                and record.get("files")
                and all(
                    HASH.fullmatch(record.get(k) or "")
                    for k in ("manifest_sha256", "canonical_sha256", "opening_sha256")
                )
            ):
                self.fail("incomplete_archive_provenance", f"{label} {cid}")


def certify(
    result, receipts, bounds, db, shift, checkpoint_source, read_items, entries
):
    key = cutoff(result)
    if not key:
        return dict(
            coverage_proven=False, reasons={"cohort_not_reached": 1}, cutoff=None
        )
    check = Evidence(key, shift, bounds)
    next_date = datetime.fromtimestamp(key[0] / 1000, UTC).date() + timedelta(days=1)
    dates = [FIRST + timedelta(days=i) for i in range((next_date - FIRST).days + 1)]
    by_day = {r["day"]: r for r in receipts}
    required = [by_day[str(d)] for d in dates if str(d) in by_day]
    source = checkpoint_source(required, bounds)
    if not valid_bounds(bounds):
        check.fail("unverified_archive_boundary_listings", "prefix")
    if source is None:
        check.fail("missing_or_mixed_checkpoint_sources", "prefix")
    if not bounds or not (
        bounds.get("start_ms", END) <= key[0] and key[0] < bounds.get("end_ms", 0)
    ):
        check.fail("cutoff_outside_published_receipts", key[0])
    if next_date > LAST:
        check.fail("following_gamma_day_outside_certified_universe", next_date)
    # Rejection records without a locatable market/date cannot be assigned after the cutoff.
    for rejected, end in db.execute(
        "select rejected.cid, markets.end_ms from rejected left join markets on markets.cid=rejected.cid"
    ):
        if end is None or end - HOUR <= key[0]:
            check.fail("unlocated_or_early_catalog_rejection", rejected)
    for day in dates:
        label = day.isoformat()
        check.gamma_day(db, day)
        doc = by_day.get(label)
        if doc is None:
            check.fail("unsealed_day", label)
            continue
        if not bounds:
            continue
        start = day_ms(day)
        current = {}
        for (raw,) in db.execute(
            "select body from markets where end_ms>=? and end_ms<?",
            (start, start + 24 * HOUR),
        ):
            m = json.loads(raw)
            if check.relevant(m):
                current[m["condition_id"]] = m
        manifest = {r["hour"]: r for r in doc["sealed_hours"]}
        if len(manifest) != len(doc["sealed_hours"]):
            check.fail("duplicate_hour_receipt", label)
        for problem in doc.get("unavailable_hours", []):
            manifest.pop(problem["hour"], None)
        seen = set()
        for item in read_items(doc):
            m = item["market"]
            cid = m["condition_id"]
            if cid in seen:
                check.fail("duplicate_market_in_receipt", cid)
            seen.add(cid)
            if cid in current:
                check.market(item, current[cid], manifest, entries)
            elif check.relevant(m):
                check.fail("market_absent_from_gamma", cid)
        if len(seen) != doc["markets"]:
            check.fail("market_count_disagrees", label)
        for cid in current.keys() - seen:
            check.fail("gamma_market_absent_from_receipt", cid)
    return dict(
        cutoff=dict(t_d=key[0], condition_id=key[1]),
        following_gamma_day=next_date.isoformat(),
        coverage_proven=not check.failures,
        reasons=dict(check.failures),
        examples=dict(check.examples),
        bbo=dict(check.bbo),
        bbo_matched=check.bbo["matched"],
        bbo_checked=sum(check.bbo.values()),
        required_days=len(dates),
        sealed_days=len(required),
        audited_markets=check.markets,
        prefix_polls=check.polls,
        proven_unmeasured_triggers=check.hidden_triggers_in_prefix,
        unlocated_unmeasured_triggers=check.hidden_triggers_unlocalised,
        archive_hours=len(check.archive_hours),
        filled_markets_closed_after_cutoff=check.delayed,
        settlement_basis="Final Gamma outcomes in decision-time order; Gamma publication times were not recorded.",
    )
