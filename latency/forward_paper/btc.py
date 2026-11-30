"""Forward lead 1 v1.3. Close BTCUSDT seconds on the first locally observed trade or timer."""

from __future__ import annotations

from collections import deque
from decimal import Decimal, InvalidOperation
import hashlib
import math
from pathlib import Path
from statistics import median
import subprocess

import numpy as np

from pmlab import fair
from pmlab.px import Px

FAIR_SHA256 = "1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e"
HISTORY = 903  # For the model at s-2: closes from s-902 through s, inclusive.


def _frozen_fair():
    if hashlib.sha256(Path(fair.__file__).read_bytes()).hexdigest() == FAIR_SHA256:
        return fair.fair_up
    # The protocol names this exact local historical revision. No download or new
    # checkout is required; verify the immutable contents before loading the copy.
    root = Path(__file__).resolve().parents[2]
    source = subprocess.check_output(["git", "show", "dcf35ed:pmlab/fair.py"], cwd=root)
    if hashlib.sha256(source).hexdigest() != FAIR_SHA256:
        raise ValueError("Frozen fair_up does not match the forward protocol")
    namespace = {"__name__": "pmlab._forward_fair", "__package__": "pmlab"}
    exec(compile(source, "dcf35ed:pmlab/fair.py", "exec"), namespace)
    return namespace["fair_up"]


def _estimate(px, sec, start, fair_up):
    price = px.price(sec)
    k = px.twap(start, 60)
    sigma = px.sigma(sec, 900)
    mean = price
    averaging_start = start + 240
    if sec > averaging_start:
        elapsed = sec - averaging_start
        mean = (
            elapsed / 60 * px.mean_between(averaging_start, sec)
            + (60 - elapsed) / 60 * price
        )
    up = fair_up(px, sec, start)
    if not all(math.isfinite(x) for x in (up, mean, k, sigma)):
        return None
    return {
        "side": "Up" if up >= 0.5 else "Down",
        "f": max(up, 1 - up),
        "f_up": up,
        "EA": mean,
        "K": k,
        "sigma": sigma,
        "sigma_model": 1.3 * sigma,
    }


def candidate(sec, td, closes, fair_up):
    start = sec // 300 * 300
    if not start + 240 <= sec + 1 <= start + 298 or len(closes) < HISTORY:
        return None
    px = Px(np.arange(sec - len(closes) + 1, sec + 1), np.asarray(closes, dtype=float))
    now = _estimate(px, sec, start, fair_up)
    prev = _estimate(px, sec - 2, start, fair_up)
    if not now or not prev or now["side"] != prev["side"]:
        return None
    if (
        min(now["f"], prev["f"]) < 0.99
        or min(abs(x["EA"] - x["K"]) for x in (now, prev)) < 18.63
    ):
        return None
    return {
        "lead": 1,
        "s": sec,
        "t0": start,
        "t_d": td,
        "side": now["side"],
        "f_s": now["f"],
        "f_prev": prev["f"],
        "f_up": now["f_up"],
        "f_up_prev": prev["f_up"],
        "EA": now["EA"],
        "EA_prev": prev["EA"],
        "K": now["K"],
        "sigma": now["sigma"],
        "sigma_prev": prev["sigma"],
        "sigma_model": now["sigma_model"],
        "limit": min(now["f"], prev["f"]) - 0.02,
        "ticket_usd": 10,
    }


def check_ask(observation, best_ask):
    """Use the best ask actually received on the model's favourite token by t_d."""
    if best_ask is None:
        return "no_book"
    try:
        ask = Decimal(str(best_ask))
    except InvalidOperation:
        return "no_book"
    if not ask.is_finite() or not 0 < ask <= 1:
        return "no_book"
    return (
        "trigger"
        if Decimal("0.50") <= ask <= Decimal(str(observation["limit"]))
        else "not_by_price"
    )


def decision_delay(compute_ms, rtt_ms):
    """Inputs are the caller's prior rolling 24h samples in milliseconds."""
    if not len(rtt_ms):
        return None
    if any(
        not math.isfinite(v) or v < 0 for series in (compute_ms, rtt_ms) for v in series
    ):
        raise ValueError("invalid timing measurement")
    compute = float(np.percentile(compute_ms, 90)) if len(compute_ms) else 0
    return max(1.0, (compute + median(rtt_ms)) / 1000 + 0.25)


class BtcEngine:
    def __init__(self, on_second, on_candidate):
        self.on_second = on_second
        self.on_candidate = on_candidate
        self.fair_up = _frozen_fair()
        self.reset()

    def reset(self):
        """Invalidate all prices on reconnect, source ID gap or unobserved local interval."""
        self.history = deque(maxlen=HISTORY)
        self.sec = None
        self.last_trade_id = None
        self.price = None
        self.last_trade_key = None
        self.trades_this_second = 0

    def _close_to(self, exclusive, received_ms, cause):
        while self.sec < exclusive:
            sec = self.sec
            self.history.append(self.price)
            self.on_second(
                {
                    "s": sec,
                    "t_d": received_ms,
                    "close": self.price,
                    "closed_by": cause,
                    "trades": self.trades_this_second,
                    "carried": self.trades_this_second == 0,
                }
            )
            signal = candidate(sec, received_ms, self.history, self.fair_up)
            if signal is not None:
                self.on_candidate(signal)
            self.sec += 1
            self.trades_this_second = 0
            self.last_trade_key = None

    def trade(self, T, trade_id, price, received_ms):
        """Consume the BTCUSDT @trade message's T, t, p and local receipt ms (in arrival order)."""
        if (
            type(T) is not int
            or T < 0
            or type(trade_id) is not int
            or trade_id < 0
            or type(received_ms) is not int
        ):
            raise ValueError("invalid trade timestamp or ID")
        price = float(price)
        if not math.isfinite(price) or price <= 0:
            raise ValueError("invalid BTC price")
        sec = T // 1000
        if self.last_trade_id is not None and trade_id <= self.last_trade_id:
            return "duplicate"
        gap = self.last_trade_id is not None and trade_id != self.last_trade_id + 1
        if gap:
            self.reset()
        if self.sec is None:
            self.sec = sec
        self.last_trade_id = trade_id
        if sec < self.sec:
            return "late"
        self._close_to(sec, received_ms, "trade")
        key = (T, trade_id)
        if self.last_trade_key is None or key > self.last_trade_key:
            self.price = price
            self.last_trade_key = key
        self.trades_this_second += 1
        return "gap" if gap else "accepted"

    def timer(self, received_ms, offset_ms):
        """Close s at Binance time >= s + 1.25. offset_ms = local minus Binance."""
        if self.sec is None or offset_ms is None:
            return
        if not math.isfinite(offset_ms):
            raise ValueError("invalid Binance clock offset")
        self._close_to(
            math.floor((received_ms - offset_ms - 250) / 1000), received_ms, "timer"
        )
