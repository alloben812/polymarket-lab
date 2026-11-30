"""Interval calibration of a public Binance UTC candle anchor on the Mac receipt clock."""


class CandleClocks:
    """Share one pair of HTTP measurements across markets at the same candle close."""

    def __init__(self, anchors, sample):
        self.anchors = set(anchors)
        self.sample = sample
        self.before = {}
        self.after = {}

    def prepare(self, payload, now):
        candle = payload.get("data", payload).get("k", {})
        end = candle.get("T")
        if (
            type(end) is not int
            or candle.get("x") is not False
            or candle.get("i") != "1m"
        ):
            return
        anchor = end + 1
        if (
            anchor in self.anchors
            and anchor not in self.before
            and 4_000 <= anchor - now <= 15_000
        ):
            self.before[anchor] = self.sample()

    def evidence(self, anchor, now):
        before = self.before.get(anchor)
        if not before or before["server_ms"] >= anchor:
            return {"clock_pair_error": "no_preclose_sample"}
        if now - before["until_ms"] < 2050:
            return {"clock_pair_error": "samples_too_close"}
        if anchor not in self.after:
            self.after[anchor] = self.sample()
        after = self.after[anchor]
        bounds = bracket(anchor, before, after)
        if bounds is None:
            return {
                "clock_pair_error": "no_valid_bracket",
                "clock_samples": [before, after],
            }
        return dict(
            source_time_bounds_ms=bounds,
            source_timing="binance_clock_bracket",
            clock_samples=[before, after],
        )


def bracket(source_ms, before, after):
    if (
        not before
        or not after
        or not before["server_ms"] < source_ms <= after["server_ms"]
    ):
        return
    span = after["from_ms"] - before["from_ms"]
    if (
        not 0 < span <= 605_000
        or abs(span - (after["mono_ns"] - before["mono_ns"]) / 1e6) > 10
    ):
        return
    # Union of endpoint offset intervals plus a conservative 1 ms/s drift allowance.
    # A step between samples that reverses before the second sample cannot be detected.
    margin = 2 + (span + 999) // 1000
    intervals = [
        (x["from_ms"] - x["server_ms"] - 1, x["until_ms"] - x["server_ms"])
        for x in (before, after)
    ]
    if max(i[0] for i in intervals) > min(i[1] for i in intervals) + margin:
        return
    return [
        source_ms + min(i[0] for i in intervals) - margin,
        source_ms + max(i[1] for i in intervals) + margin,
    ]
