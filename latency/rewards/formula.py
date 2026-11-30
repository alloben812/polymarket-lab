"""Single-snapshot, flat minimum quote at the best bid on each outcome (k=0)."""

from math import isfinite

SCALE = 1_000_000


def levels(book, side):
    parsed = {}
    for price, size in book[side]:
        p = float(price) * SCALE
        n = float(size)
        key = round(p)
        if (
            abs(key - p) > 1e-6
            or not 0 < key < SCALE
            or key in parsed
            or n <= 0
            or not isfinite(n)
        ):
            raise ValueError("invalid_level")
        parsed[key] = n
    if not parsed:
        raise ValueError("empty_side")
    return parsed


def maker_score(bid, ask, central):
    return max(min(bid, ask), max(bid, ask) / 3) if central else min(bid, ask)


def evaluate(yes, no, minimum, band_cents):
    """Use only canonical depth. Confirm the opposite book mirrors both best prices."""
    size = float(minimum)
    band = float(band_cents) * (SCALE / 100)
    if not (size > 0 and 0 < band <= SCALE and isfinite(size)):
        raise ValueError("invalid_parameters")
    bids, asks = levels(yes, "bids"), levels(yes, "asks")
    best_bid, best_ask = max(bids), min(asks)
    if best_bid >= best_ask:
        raise ValueError("crossed")
    if (
        max(levels(no, "bids")) != SCALE - best_ask
        or min(levels(no, "asks")) != SCALE - best_bid
    ):
        raise ValueError("mirror_mismatch")
    tick = round(float(yes["tick_size"]) * SCALE)
    if (
        not 0 < tick < SCALE
        or round(float(no["tick_size"]) * SCALE) != tick
        or best_bid % tick
        or best_ask % tick
        or best_bid < tick
        or best_ask > SCALE - tick
    ):
        raise ValueError("off_tick")
    # Each extra minimum-size quote at k=0 qualifies its best level for the midpoint.
    midpoint = (best_bid + best_ask) / 2
    central = SCALE / 10 <= midpoint <= 9 * SCALE / 10

    def side(depth, buying_yes):
        score = collateral = all_collateral = 0.0
        for price, amount in depth.items():
            distance = abs(price - midpoint)
            if distance >= band:
                continue
            dollars = amount * (price if buying_yes else SCALE - price) / SCALE
            all_collateral += dollars
            if amount >= size:
                score += amount * (1 - distance / band) ** 2
                collateral += dollars
        return score, collateral, all_collateral

    q1, d1, all1 = side(bids, True)
    q2, d2, all2 = side(asks, False)
    competitor = min(q1, q2) + (abs(q1 - q2) / 3 if central else 0)
    single = maker_score(q1, q2, central)
    distance = (best_ask - best_bid) / 2
    own = size * (1 - distance / band) ** 2 if distance < band else 0
    return dict(
        competitor=competitor,
        band_depth_usd=d1 + d2,
        all_depth_usd=all1 + all2,
        share=own / (competitor + own) if own else 0,
        one_maker_share=own / (single + own) if own else 0,
        capital=size * (best_bid + SCALE - best_ask) / SCALE,
        inside=distance < band,
    )
