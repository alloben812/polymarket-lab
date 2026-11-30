"""Score the frozen archive replay of lead 3 on its ordered UTC polling grid."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
import math
from zoneinfo import ZoneInfo

from pmlab.stats import ratio_cluster
from tools.forward_verdict.paper import book_violations

D = Decimal
DAY = 86_400_000
START = int(datetime(2026, 8, 18, tzinfo=UTC).timestamp() * 1000)
END = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
NEW_YORK = ZoneInfo("America/New_York")
ENTRY = {"filled", "missed", "below_min"}
MIN_PNL = D("0.135")


def _instant(ms, zone=UTC):
    return datetime.fromtimestamp(ms / 1000, zone)


def _asset_day(row):
    if row.get("cluster"):
        asset, day = row["cluster"].rsplit(" ", 1)
    else:
        asset, day = row["asset"], row.get("asset_day")
    end = row.get("end_ms")
    if end is None and row.get("endDate"):
        stamp = datetime.fromisoformat(row["endDate"].replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError("endDate requires a UTC offset")
        end = int(stamp.timestamp() * 1000)
    if end is not None:
        expected = _instant(end, NEW_YORK).date().isoformat()
        if day is not None and day != expected:
            raise ValueError("asset-day disagrees with endDate ET")
        day = expected
    if (
        not asset
        or not isinstance(day, str)
        or date.fromisoformat(day).isoformat() != day
    ):
        raise ValueError("missing asset or New York end date")
    return asset, day


class Totals:
    def __init__(self):
        self.n = 0
        self.pnl = D(0)
        self.by_cluster = defaultdict(lambda: [D(0), 0])
        self.losses = []

    def add(self, row, market, cluster, pnl):
        self.n += 1
        self.pnl += pnl
        group = self.by_cluster[cluster]
        group[0] += pnl
        group[1] += 1
        if not row["won"]:
            self.losses.append(
                dict(
                    market=market,
                    slug=row.get("slug"),
                    t_d=row["t_d"],
                    date_utc=_instant(row["t_d"]).date().isoformat(),
                    asset=cluster[0],
                    asset_day=cluster[1],
                    pnl_usd=float(pnl),
                )
            )

    def report(self):
        mean, se, t = ratio_cluster(
            [float(g[0]) for g in self.by_cluster.values()],
            [g[1] for g in self.by_cluster.values()],
        )

        def finite(value):
            return value if math.isfinite(value) else None

        return dict(
            filled=self.n,
            asset_days=len(self.by_cluster),
            losses=len(self.losses),
            total_usd=float(self.pnl),
            mean_usd=finite(mean),
            se=finite(se),
            lower90=finite(mean - 1.2816 * se),
            t=finite(t),
        )


def summarize(
    rows,
    *,
    coverage_complete,
    bbo_matched,
    bbo_checked,
    discovery_start=None,
    discovery_end=None,
    ordered=False,
    as_of_ms=END,
    registered_sources=None,
):
    """Rows contain archive polling decisions, official won and fee-inclusive cost_usd.

    ordered=True accepts a streaming cursor in (t_d, market) order. coverage_complete
    covers the entire chronological prefix needed for a verdict; an unavailable hour
    or uncertain market universe must be surfaced by the caller. as_of_ms is the
    exclusive covered horizon. Shifted phase replays are supplied separately.
    """
    if registered_sources is not None and not isinstance(registered_sources, dict):
        raise ValueError("registered_sources must be a mapping")
    if not START <= as_of_ms <= END or not 0 <= bbo_matched <= bbo_checked:
        raise ValueError("invalid archive time horizon or quote counts")
    if bool(discovery_start) != bool(discovery_end):
        raise ValueError("provide both discovery dates")

    def market_id(r):
        return r.get("condition_id") or r.get("market")

    def key(r):
        return (r["t_d"], market_id(r))

    statuses = {
        s: 0 for s in ("filled", "missed", "below_min", "not_by_book", "not_by_price")
    }
    counts, all_counts = Counter(statuses), Counter(statuses)
    entry_by_outcome = Counter()
    totals, all_totals = Totals(), Totals()
    groups = defaultdict(lambda: defaultdict(Totals))
    invalid, unresolved, seen_fills = [], set(), set()
    previous = cutoff_key = fourth_at = None
    slip = missed_net = D(0)
    price_pairs = hypothetical_n = 0
    for row in rows if ordered else sorted(rows, key=key):
        td, market = key(row)
        if not market or type(td) is not int or not START <= td < as_of_ms:
            raise ValueError("decision outside the covered archive or without a market")
        if previous is not None and (td, market) <= previous:
            raise ValueError("duplicate primary poll or decisions out of order")
        previous = (td, market)
        state = row["status"]
        if not state:
            raise ValueError("empty decision status")
        all_counts[state] += 1
        in_sample = fourth_at is None and (
            cutoff_key is None or (td, market) <= cutoff_key
        )
        if in_sample:
            counts[state] += 1
        if state not in ENTRY:
            continue
        won = row.get("won")
        if won is not None and type(won) is not bool:
            raise ValueError("won must be an official binary outcome or None")
        if in_sample and won is not None:
            entry_by_outcome[("won" if won else "lost", state)] += 1
        if state != "filled":
            ask = row.get("ask_at_trigger")
            if in_sample and won is not None and ask is not None:
                p = D(str(ask))
                if not 0 < p < 1:
                    raise ValueError("invalid missed trigger ask")
                qty = D(10) / p
                missed_net += (qty if won else 0) - 10 - D(".01") * p * (1 - p) * qty
                hypothetical_n += 1
            continue
        if market in seen_fills:
            raise ValueError("more than one filled ticket for a market")
        seen_fills.add(market)
        violations = book_violations(row)
        if violations:
            if in_sample:
                invalid.append(dict(market=market, t_d=td, reasons=violations))
            continue
        if won is None:
            unresolved.add(market)
            continue
        cluster = _asset_day(row)
        shares = D(str(row["shares"]))
        cost = D(str(row.get("cost_usd", row.get("cost"))))
        if not shares.is_finite() or not cost.is_finite() or shares <= 0 or cost <= 0:
            raise ValueError("invalid filled quantity or fee-inclusive cost")
        pnl = (shares if won else D(0)) - cost
        all_totals.add(row, market, cluster, pnl)
        if not in_sample:
            continue
        totals.add(row, market, cluster, pnl)
        day = _instant(td).date()
        breakdown = dict(
            month=day.strftime("%Y-%m"),
            weekday="weekend" if day.weekday() >= 5 else "weekday",
            asset=cluster[0],
            market_class=row.get("market_type") or row.get("family") or "unknown",
        )
        if discovery_start is not None:
            d = day.isoformat()
            breakdown["discovery"] = (
                "before"
                if d < str(discovery_start)
                else "after"
                if d > str(discovery_end)
                else "inside"
            )
        for group, bucket in breakdown.items():
            groups[group][bucket].add(row, market, cluster, pnl)
        if row.get("avg_px") is not None:
            slip += D(str(row["avg_px"])) - D(str(row["ask_at_trigger"]))
            price_pairs += 1
        if len(totals.losses) >= 4:
            fourth_at = td
        if cutoff_key is None and totals.n >= 270 and len(totals.by_cluster) >= 120:
            calendar = START + 42 * DAY
            # If the calendar gate completes later, the cohort is already full
            # before the next poll. Otherwise this exact ticket closes the cohort.
            cutoff_key = (calendar, "") if td < calendar else (td, market)
    bbo_ok = bool(bbo_checked) and bbo_matched * 100 >= 97 * bbo_checked
    cutoff = cutoff_key[0] if cutoff_key else None
    end = min(as_of_ms, fourth_at if fourth_at is not None else cutoff or as_of_ms)
    days = (end - START) / DAY
    volume = totals.n >= 270 and len(totals.by_cluster) >= 120 and days >= 42
    mean_ok = totals.n > 0 and totals.pnl >= MIN_PNL * totals.n
    if not coverage_complete or not bbo_ok:
        verdict = "INCONCLUSIVE"
    elif fourth_at is not None or (volume and (invalid or not mean_ok)):
        verdict = "ARCHIVE-FAIL"
    elif volume:
        verdict = "ARCHIVE-PASS"
    else:
        verdict = "INCONCLUSIVE"
    missed = counts["missed"] + counts["below_min"]
    entries = counts["filled"] + missed
    return dict(
        verdict=verdict,
        decision_counts=dict(counts),
        all_decision_counts=dict(all_counts),
        coverage_complete=bool(coverage_complete),
        bbo_matched=bbo_matched,
        bbo_checked=bbo_checked,
        bbo_match_fraction=bbo_matched / bbo_checked if bbo_checked else None,
        passes_97_percent=bbo_ok,
        volume_met=volume,
        mean_at_least_0135=mean_ok,
        losses_at_most_three=len(totals.losses) <= 3,
        rule_violations=invalid,
        unresolved_markets=sorted(unresolved),
        losing_tickets=totals.losses,
        sample=totals.report(),
        full_archive=all_totals.report(),
        ordered_stop_ms=fourth_at,
        sample_end_ms=end,
        sample_cutoff_market=cutoff_key[1] if cutoff_key and not fourth_at else None,
        elapsed_calendar_days=days,
        tickets_per_day=totals.n / days if days else None,
        fill_fraction=counts["filled"] / entries if entries else None,
        missed_fraction=missed / entries if entries else None,
        hypothetical_missed_tickets=hypothetical_n,
        hypothetical_missed_pnl_usd=float(missed_net) if hypothetical_n else None,
        avg_execution_minus_trigger_usd=float(slip / price_pairs)
        if price_pairs
        else None,
        by_outcome={
            out: {s: entry_by_outcome[out, s] for s in sorted(ENTRY)}
            for out in ("won", "lost")
        },
        breakdown={
            g: {k: v.report() for k, v in sorted(data.items())}
            for g, data in groups.items()
        },
    )
