"""Reconcile the lifetime of Seattle's 19-cent NO level against two public tapes."""

from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from latency.rewards import trades
from .annual_signals import universe
from .recorder import entries
from .seattle_cli_window import ROOT, prints_and_tops

START = int(datetime(2026, 12, 1, 5, 40, tzinfo=UTC).timestamp())
END = int(datetime(2026, 12, 1, 6, 5, tzinfo=UTC).timestamp())
PRICE = Decimal("0.19")


def measure():
    first = json.loads(
        Path(__file__).with_name("seatac-cli-0221-20261201.json").read_bytes()
    )
    cid, token = (first["scope_market"][key] for key in ("condition_id", "no_token"))
    home = ROOT / "recorder"
    ws = prints_and_tops(home, token, START * 10**9, END * 10**9)
    header = next(entries(home / "segments" / ws["segments"][0]["file"]))[3]
    u = universe(home, header)
    pair = u.markets[u.market_index[u.tokens[token]["i"]]]["tokens"]
    if len(pair) != 2 or token not in pair:
        raise ValueError("unknown token pair")
    changes = []
    for r in ws["mirrored_eligible_changes"]:
        asks = r["eligible_mirrored_no_asks"]
        if asks is None:
            raise ValueError("unknown depth in price episode")
        size = dict(asks).get(str(PRICE), "0")
        if not changes or changes[-1]["size"] != size:
            changes.append(
                dict(
                    recv_ns=r["as_of_recv_ns"],
                    size=size,
                    best_no_ask=asks[0] if asks else None,
                )
            )
    if ws.get("depth_gaps") or len({s["session"] for s in ws["segments"]}) != 1:
        raise ValueError("interrupted price episode")
    # The first zero is the covered baseline; the last is the observed removal.
    if (
        len(changes) < 3
        or changes[0]["size"] != "0"
        or changes[-1]["size"] != "0"
        or any(c["size"] == "0" for c in changes[1:-1])
    ):
        raise ValueError("the requested interval does not bracket a single appearance")

    tape = ROOT.parent / "rewards"
    manifests = []
    executions = []
    for tick in range(START // 60, END // 60):
        filename = trades.slot_path(tape, tick)
        packed = filename.read_bytes()
        s = json.loads(zstandard.ZstdDecompressor().decompress(packed))
        coverage = trades.market_tokens(tape, tick)
        if any(coverage.get(t) != cid for t in pair):
            raise ValueError("trade-slot subscription does not cover both tokens")
        if not (
            s["minute"] == tick
            and s["complete"]
            and s["bracket_older_s"] < tick * 60
            and s["bracket_latest_s"] >= (tick + 1) * 60
        ):
            raise ValueError("unbracketed public trade minute")
        selected = [r for r in s["rewarded_prints"] if r[1] == cid]
        if len(selected) != s["counts"].get(cid, 0) or any(
            r[2] not in pair for r in selected
        ):
            raise ValueError("incomplete token-level trade attribution")
        digest = sha256(packed).hexdigest()
        manifests.append(f"{tick} {digest}\n")
        for ts, _, asset, side, px, shares in selected:
            executions.append(
                dict(
                    second=ts,
                    token=asset,
                    outcome="NO" if asset == token else "YES",
                    side=side,
                    price=str(px),
                    shares=str(shares),
                    source_sha256=digest,
                )
            )
    no_at_price = [
        e for e in executions if e["token"] == token and Decimal(e["price"]) == PRICE
    ]
    total = sum((Decimal(e["shares"]) for e in no_at_price), Decimal(0))
    return dict(
        start_utc=datetime.fromtimestamp(START, UTC).isoformat(),
        end_exclusive_utc=datetime.fromtimestamp(END, UTC).isoformat(),
        condition_id=cid,
        no_token=token,
        ws_segments=ws["segments"],
        observed_size_transitions=changes,
        displayed_ns=changes[-1]["recv_ns"] - changes[1]["recv_ns"],
        final_displayed_size_ns=changes[-1]["recv_ns"] - changes[-2]["recv_ns"],
        direct_no_ws=ws["direct_no_events"],
        complete_public_trade_minutes=len(manifests),
        both_tokens_mapped_in_every_slot=True,
        trade_slot_manifest_sha256=sha256("".join(manifests).encode()).hexdigest(),
        all_pair_public_trades=executions,
        no_at_019_trades=len(no_at_price),
        no_at_019_shares=str(total.normalize()),
        no_at_019_gross_usd=str((total * PRICE).normalize()),
    )


if __name__ == "__main__":
    print(json.dumps(measure(), ensure_ascii=False, indent=2))
