"""Shared helpers for R3-03 (see NOTES_IMPL.md)."""
import csv, gzip, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATA = ROOT / "data" / "r03_modal_bucket"
EVD = DATA / "events"
H24, H6 = 86400, 21600
VARIANTS = [(h, leg, band) for h in (24, 6) for leg in ("A", "B") for band in ((0.40, 0.90), (0.50, 0.70))]


def vname(i):
    h, leg, band = VARIANTS[i]
    return f"v{i}:H{h}/{leg}/{band[0]:.2f}-{band[1]:.2f}"


def load_event(slug):
    with gzip.open(EVD / (slug + ".json.gz"), "rt") as f:
        return json.load(f)


def jl(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def ts(s):
    from datetime import datetime, timezone
    if not s:
        return None
    s = str(s).strip().replace(" ", "T")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


_NUM = re.compile(r"-?\d[\d,]*\.?\d*")
_LOW = ("or below", "or less", "or lower")
_HIGH = ("or above", "or more", "or higher", "or greater")


def order_key(title):
    """-> (class, number) or None if not parseable (NOTES_IMPL.md section 4)."""
    t = (title or "").strip().lower()
    cls = 1
    if any(x in t for x in _LOW) or t.startswith(("<", "≤", "under", "below")):
        cls = 0
    elif any(x in t for x in _HIGH) or t.startswith((">", "≥", "over", "above")) or t.rstrip().endswith("+"):
        cls = 2
    m = _NUM.search(t)
    num = None
    if m:
        try:
            num = float(m.group(0).replace(",", ""))
        except ValueError:
            num = None
    if num is None:
        return None
    return (cls, num)


def fee_per_share(q, rate=0.01):
    return rate * q * (1.0 - q)
