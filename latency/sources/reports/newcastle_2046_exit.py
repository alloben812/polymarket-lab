"""Value Newcastle YES at the fixed direct quote change and one order delay later."""

from decimal import Decimal
from hashlib import file_digest
import json

from pmlab.fees import taker_fee
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import paper, read_feed, top, update
from latency.sources.first_reaction import Tape

ROOT = DATA / "sources" / "1796243891950"
CID = "0x192323245948fd7cdfd699146e704224e9e5b2707fba3a03f24eca571a16675f"
FACT_MS = 1796244401092
BUDGET = 50


def valuation(fill, bids, rate):
    left = Decimal(str(fill["shares"]))
    gross = fees = Decimal("0")
    legs = []
    for price, visible in sorted(bids.items(), reverse=True):
        if not left:
            break
        amount = min(visible, left)
        fee = Decimal(str(taker_fee(float(amount), float(price), rate)))
        gross += price * amount
        fees += fee
        left -= amount
        legs.append(dict(price=price, size=amount, visible=visible, fee=fee))
    assert not left
    return dict(
        legs=legs,
        gross=gross,
        exit_fee=fees,
        net_proceeds=gross - fees,
        pnl=gross - fees - Decimal(str(fill["cost"])) - Decimal(str(fill["fee"])),
    )


def report():
    reduced = json.loads((ROOT.parent / "reduced" / (ROOT.name + ".json")).read_bytes())
    hashes = {}
    for name, expected in (
        ("book.jsonl.gz", reduced["files"]["book.jsonl.gz"]),
        ("sports.jsonl.gz", reduced["files"]["sports.jsonl.gz"]),
        ("manifest.json", reduced["manifest_sha256"]),
    ):
        with (ROOT / name).open("rb") as stream:
            hashes[name] = file_digest(stream, "sha256").hexdigest()
        assert hashes[name] == expected
    assert (
        hashes["book.jsonl.gz"]
        == "30ec13487d6abf2f8c8d0c36ff837652811b3d647b8a76357ef0eefd9eb9be19"
    )
    (market,) = (
        m
        for m in json.loads((ROOT / "manifest.json").read_bytes())["markets"]
        if m["condition_id"] == CID
    )
    (fact,) = (
        r["f"]
        for r in read_feed(ROOT / "sports.jsonl.gz")
        if r["t"] == "fact" and r["ms"] == FACT_MS and r["f"]["condition_id"] == CID
    )
    assert fact["outcome"] == "Yes" and fact["key"].endswith("/(1, 0)/False")
    token = market["tokens"]["Yes"]
    assert fact["token"] == token and market["slug"] == "epl-new-mun-2026-12-02-new"
    (saved,) = (
        r
        for r in reduced["facts"]
        if r["condition_id"] == CID and r["received_ms"] == FACT_MS
    )
    reaction = saved["first_reaction"]["quote"]
    assert reaction["leg"] == "direct" and reaction["quality"] == "observed"
    quote_time = reaction["received_ms"]
    assert quote_time == FACT_MS + 5422 and reaction["new_bbo"] == ["0.59", "0.6"]
    assert saved["paper"] is None
    delay_ms = round(market["delay_s"] * 1000) + 250
    assert delay_ms == 1250
    marks = {
        "receipt": FACT_MS,
        "entry": FACT_MS + delay_ms,
        "delayed_exit": quote_time + delay_ms,
    }
    tape, book = Tape({token}), {"bid": {}, "ask": {}}
    latest, exit_rows, bids_at = {}, [], {}
    entry_sizes = []
    unconfirmed_entry_updates = 0
    for ordinal, row in enumerate(read_feed(ROOT / "book.jsonl.gz")):
        ms, kind = row["ms"], row["t"]
        if ms > marks["delayed_exit"]:
            break
        if kind in ("gap", "segment"):
            assert ms < FACT_MS
            book = {"bid": {}, "ask": {}}
            tape.accept(row)
        if kind != "market" or row["e"]["asset_id"] != token:
            continue
        e = row["e"]
        tape.accept(row)
        if e["event_type"] not in ("book", "price_change", "best_bid_ask"):
            continue
        if e["event_type"] != "best_bid_ask":
            update(book, e)
        published = tape.previous.get(token)
        reconstructed = top(book)
        valid = (
            token in tape.books
            and published == reconstructed
            and None not in reconstructed
        )
        if ms < FACT_MS - 60000:
            continue
        state = dict(
            row=ordinal,
            ms=ms,
            kind=e["event_type"],
            bbo=published,
            reconstructed=reconstructed,
            depth_agrees=valid,
            bid_size=book["bid"].get(reconstructed[0]),
            ask_size=book["ask"].get(reconstructed[1]),
        )
        if FACT_MS < ms <= marks["entry"]:
            if valid:
                entry_sizes.append(book["ask"].get(Decimal(".59"), Decimal(0)))
            else:
                unconfirmed_entry_updates += 1
        for label, at in marks.items():
            if ms <= at:
                latest[label] = state
                if label == "delayed_exit":
                    bids_at[label] = book["bid"].copy() if valid else {}
        if ms == quote_time:
            exit_rows.append(state)
            if (
                "first_confirmed" not in bids_at
                and valid
                and published == tuple(map(Decimal, reaction["new_bbo"]))
            ):
                latest["first_confirmed"] = state
                bids_at["first_confirmed"] = book["bid"].copy()
    assert not tape.clock_reversal
    assert all(
        latest[k]["depth_agrees"] for k in ("receipt", "entry", "first_confirmed")
    )
    assert not exit_rows[0]["depth_agrees"] and exit_rows[0]["kind"] == "best_bid_ask"
    assert latest["first_confirmed"]["kind"] == "book"
    quoted = latest["entry"]
    assert quoted["bbo"] == (Decimal(".58"), Decimal(".59")) and quoted[
        "ask_size"
    ] == Decimal("1302.28")
    fill = paper({quoted["bbo"][1]: quoted["ask_size"]}, BUDGET, market["fee_rate"])
    assert fill["shares"] >= float(market["min_order_size"])
    return dict(
        condition_id=CID,
        token=token,
        market=market["slug"],
        marks=marks,
        quote_ms=quote_time,
        delay_s=market["delay_s"],
        fee_rate=market["fee_rate"],
        min_order_size=market["min_order_size"],
        file_sha256=hashes,
        states=latest,
        first_change_direct_rows=exit_rows,
        budget=BUDGET,
        entry=fill,
        interval_ask_size_min=min([latest["receipt"]["ask_size"], *entry_sizes]),
        interval_confirmed_updates=len(entry_sizes),
        interval_unconfirmed_updates=unconfirmed_entry_updates,
        exit_valuations={
            label: valuation(fill, bids, market["fee_rate"]) if bids else None
            for label, bids in bids_at.items()
        },
        recorded_44_paper=saved["paper"],
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        output = report()
    print(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2, default=str))
