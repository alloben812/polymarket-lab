"""Compare local HTTP receipt times in three adjacent 12-minute C12 windows on December 1."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
import json
from statistics import median

from latency.rewards.capture import ROOT, records
from latency.rewards.quoter_probe import read_receipt


def stamp(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%H:%M")


def summarize(start):
    elapsed = defaultdict(list)
    probes, starts = [], []
    errors = Counter()
    attempts = 0
    empty = []
    for t in range(start, start + 12):
        slot = json.loads((ROOT / "slots" / f"{t}.json").read_bytes())
        attempts += slot["requests"]
        starts.append(slot["requested_ms"] - t * 60000)
        errors.update(e["stage"] + "/" + e["reason"] for e in slot["errors"])
        if slot["both_books"] == 0:
            empty.append(stamp(t))
        with records(ROOT / "minutes" / f"{t}.jsonl.zst") as rows:
            for row in rows:
                if "sent_ms" in row:
                    elapsed[row["type"]].append(row["received_ms"] - row["sent_ms"])
                if row["type"] == "end" and row["finished_ms"] != slot["finished_ms"]:
                    raise ValueError("slot and sealed file differ")
        probe = read_receipt(ROOT / "quoter", t)
        if probe.get("sent_ms") is not None and probe.get("received_ms") is not None:
            probes.append(probe["received_ms"] - probe["sent_ms"])

    def metrics(values):
        return dict(n=len(values), median_ms=median(values), max_ms=max(values))

    return dict(start_utc=stamp(start), stop_exclusive_utc=stamp(start + 12),
                attempted_requests=attempts, accepted_http={k: metrics(v) for k, v in elapsed.items()},
                accepted_http_total_ms=sum(map(sum, elapsed.values())), actual_start_lag=metrics(starts),
                independent_probe_with_receipt=metrics(probes), errors=dict(errors), zero_pair_minutes=empty)


if __name__ == "__main__":
    first = int(datetime(2026, 12, 1, 7, 59, tzinfo=UTC).timestamp()) // 60
    print(json.dumps([summarize(t) for t in (first - 12, first, first + 12)], indent=2))
