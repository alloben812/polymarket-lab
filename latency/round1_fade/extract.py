"""Filter before Python materialisation; checkpoint complete source groups in SQLite."""

from collections import Counter
import json, sqlite3, zlib
from datetime import datetime, timezone
from pathlib import Path
import pyarrow as pa
import pyarrow.compute as pc
from latency.book_gate.frames import venue_ms
from .ranges import open_part
from .source import Pause, permitted
from .engine import HOUR

COLS = dict(
    last_trade_price=("price",),
    book=("bids", "asks"),
    price_change=("side", "price", "size"),
    best_bid_ask=("best_bid", "best_ask"),
    market_resolved=(),
)
COMMON = ("event_type", "market", "asset_id", "timestamp", "recv_lag_ms", "row_ordinal")
OPEN = (
    "market",
    "asset_id",
    "bids",
    "asks",
    "book_as_of",
    "book_source",
    "best_bid",
    "best_ask",
    "bba_as_of",
    "derived",
    "resolved",
)


def milliseconds(h):
    return int(
        datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc).timestamp()
        * 1000
    )


def hour(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H")


def unpack(b):
    return json.loads(zlib.decompress(b))


def pack(x):
    return zlib.compress(
        json.dumps(x, separators=(",", ":"), allow_nan=False).encode(), 1
    )


def spool(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA temp_store=FILE")
    db.executescript("""CREATE TABLE IF NOT EXISTS rows(h TEXT,cid TEXT,kind TEXT,rt INTEGER,raw BLOB);
     CREATE INDEX IF NOT EXISTS select_rows ON rows(cid,h,kind);
     CREATE TABLE IF NOT EXISTS closures(h TEXT,cid TEXT,PRIMARY KEY(h,cid));
     CREATE TABLE IF NOT EXISTS seeds(h TEXT,cid TEXT,asset INTEGER,raw BLOB,PRIMARY KEY(h,cid,asset));
     CREATE TABLE IF NOT EXISTS groups(name TEXT,h TEXT,mode TEXT,ix INTEGER,PRIMARY KEY(name,h,mode,ix));""")
    return db


def stats(g, name):
    for j in range(g.num_columns):
        c = g.column(j)
        if c.path_in_schema == name:
            return c.statistics
    return None


def compatible(s, keys):
    return not s or not s.has_min_max or any(s.min <= k <= s.max for k in keys)


def required(s, kinds):
    return [k for k in kinds if compatible(s, [k])]


def ar_filter(table, name, values):
    return pc.is_in(table.column(name).cast(values.type), value_set=values)


def encode_levels(raw):
    if raw is None:
        raise ValueError("missing book side")
    return [[float(x["price"]), float(x["size"])] for x in raw if float(x["size"]) > 0]


def price(v):
    if v is None:
        return None
    n = float(v)
    if not 0 <= n <= 1:
        raise ValueError("invalid price")
    return n


def normalize(row, tokenmap):
    k = row["event_type"]
    ts = venue_ms(row["timestamp"])
    rt = ts + row["recv_lag_ms"]
    token = tokenmap.get(row.get("asset_id"))
    if k != "market_resolved" and token is None:
        raise ValueError("archived token absent from Gamma pair")
    r = dict(kind=k, ts=ts, rt=rt, ord=row["row_ordinal"], token=token)
    if k == "book":
        r.update(bids=encode_levels(row["bids"]), asks=encode_levels(row["asks"]))
    if k == "best_bid_ask":
        r.update(bb=price(row["best_bid"]), ba=price(row["best_ask"]))
        if r["bb"] is None:
            r["bb"] = 0.0
        if r["ba"] is None:
            r["ba"] = 1.0
    if k in ("last_trade_price", "price_change"):
        r["px"] = price(row["price"])
        if r["px"] is None:
            raise ValueError("missing price")
    if k == "price_change":
        if row["side"] not in ("BUY", "SELL") or row["size"] is None or row["size"] < 0:
            raise ValueError("invalid depth delta")
        r.update(side=row["side"], size=float(row["size"]))
    return r


def extract(root, cache, db, h, proof, markets, mode, central_start):
    if not markets:
        return
    cids = {bytes.fromhex(cid[2:]): cit for cid, cit in markets.items()}
    ids = pa.array(sorted(cids), type=pa.binary(32))
    tokenmaps = {
        cid: {int(a).to_bytes(32, "big"): i for i, a in enumerate(m["tokens"])}
        for cid, m in cids.items()
    }
    kinds = (
        ["last_trade_price"]
        if mode == "prints"
        else [k for k in COLS if k != "last_trade_price"]
    )
    for spec in proof["files"]:
        is_open = spec["role"] == "opening_state"
        if is_open != (mode in ("opening", "resolution")):
            continue
        name = spec["file"]
        done = {
            x[0]
            for x in db.execute(
                "SELECT ix FROM groups WHERE name=? AND h=? AND mode=?", (name, h, mode)
            )
        }
        if len(done) == spec["row_groups"]:
            continue
        pf = open_part(cache, h, spec)
        for i in range(pf.metadata.num_row_groups):
            if i in done:
                continue
            permitted(root)
            g = pf.metadata.row_group(i)
            groupk = required(stats(g, "event_type"), kinds)
            cache.wire.update(
                stage="selecting_" + mode,
                file=name,
                source_hour=h,
                row_group=i,
                groups_total=pf.metadata.num_row_groups,
            )
            with db:
                if (is_open or groupk) and compatible(stats(g, "market"), cids):
                    # A projected market column is small, even if opening depth has one giant row group.
                    marketcol = pf.read_row_group(
                        i, columns=["market"], use_threads=False
                    )
                    if bool(pc.any(ar_filter(marketcol, "market", ids)).as_py()):
                        names = {
                            g.column(j).path_in_schema.split(".")[0]
                            for j in range(g.num_columns)
                        }
                        cols = (
                            list(set(OPEN) & names)
                            if is_open
                            else list(
                                set(COMMON) | {c for k in groupk for c in COLS[k]}
                            )
                        )
                        if mode == "resolution":
                            cols = ["market", "resolved"]
                        for batch in pf.iter_batches(
                            batch_size=512 if is_open or "book" in groupk else 4096,
                            row_groups=[i],
                            columns=cols,
                            use_threads=False,
                        ):
                            table = pa.Table.from_batches([batch])
                            for row in table.filter(
                                ar_filter(table, "market", ids)
                            ).to_pylist():
                                key = row["market"]
                                cid = cids[key]["cid"]
                                tok = tokenmaps[key]
                                if mode == "resolution":
                                    if row.get("resolved") is True:
                                        db.execute(
                                            "INSERT OR IGNORE INTO closures VALUES(?,?)",
                                            (h, cid),
                                        )
                                    continue
                                if is_open:
                                    asset = tok.get(row["asset_id"])
                                    if asset is None or row.get("derived") is not False:
                                        continue
                                    at = milliseconds(h)
                                    depth_stamp = row.get("book_as_of")
                                    bbo_stamp = row.get("bba_as_of")
                                    depth_asof = (
                                        venue_ms(depth_stamp)
                                        if depth_stamp is not None
                                        else None
                                    )
                                    bbo_asof = (
                                        venue_ms(bbo_stamp)
                                        if bbo_stamp is not None
                                        else None
                                    )
                                    if depth_asof is not None and (
                                        depth_asof >= at
                                        or row.get("bids") is None
                                        or row.get("asks") is None
                                    ):
                                        depth_asof = None
                                    if bbo_asof is not None and bbo_asof >= at:
                                        bbo_asof = None
                                    seed = dict(
                                        at=at,
                                        depth_asof=depth_asof,
                                        bbo_asof=bbo_asof,
                                        bb=price(row.get("best_bid")) or 0,
                                        ba=price(row.get("best_ask"))
                                        if row.get("best_ask") is not None
                                        else 1,
                                        bids=encode_levels(row.get("bids") or []),
                                        asks=encode_levels(row.get("asks") or []),
                                        resolved=row.get("resolved") is True,
                                    )
                                    db.execute(
                                        "INSERT INTO seeds VALUES (?,?,?,?)",
                                        (h, cid, asset, pack(seed)),
                                    )
                                elif row["event_type"] in groupk:
                                    r = normalize(row, tok)
                                    if r["rt"] > central_start + HOUR + 800000:
                                        continue
                                    db.execute(
                                        "INSERT INTO rows VALUES (?,?,?,?,?)",
                                        (h, cid, r["kind"], r["rt"], pack(r)),
                                    )
                db.execute("INSERT INTO groups VALUES(?,?,?,?)", (name, h, mode, i))


def prints(db, cid):
    result = []
    for (blob,) in db.execute(
        "SELECT raw FROM rows WHERE cid=? AND kind='last_trade_price'", (cid,)
    ):
        r = unpack(blob)
        result.append(
            (r["rt"], r["ts"], r["ord"], r["px"] if r["token"] == 0 else 1 - r["px"])
        )
    return result


def check_market_memory(db, cid):
    # All three partitions are materialized together for one replay. Row count
    # bounds the fixed dictionary cost; decompressed JSON bytes bound large ladders.
    total = db.execute("SELECT count(*) FROM tape WHERE cid=?", (cid,)).fetchone()[0]
    unpacked = 0
    for (raw,) in db.execute(
        "SELECT raw FROM rows WHERE cid=? UNION ALL SELECT raw FROM seeds WHERE cid=?",
        (cid, cid),
    ):
        total += 1
        unpacked += len(zlib.decompress(raw))
        if total > 450000 or unpacked > 90000000:
            raise Pause("memory_guard")
    if total > 450000:
        raise Pause("memory_guard")


def events(db, h, cid):
    count = db.execute(
        "SELECT count(*) FROM rows WHERE h=? AND cid=?", (h, cid)
    ).fetchone()[0]
    # An unusually large market uses a separate diagnostic, never a partial array.
    if count > 650000:
        raise ValueError("single-market RAM limit")
    return dict(
        hour_start=milliseconds(h),
        resolved_opening=db.execute(
            "SELECT 1 FROM closures WHERE h=? AND cid=?", (h, cid)
        ).fetchone()
        is not None,
        rows=[
            unpack(r[0])
            for r in db.execute("SELECT raw FROM rows WHERE h=? AND cid=?", (h, cid))
        ],
        opening={
            asset: unpack(raw)
            for asset, raw in db.execute(
                "SELECT asset,raw FROM seeds WHERE h=? AND cid=?", (h, cid)
            )
        },
    )


def discover(root, cache, db, h, proof, central_start):
    """Low-bandwidth blind pass: all sports prints, before any outcome lookup."""
    db.execute(
        "CREATE TABLE IF NOT EXISTS tape(h TEXT,cid TEXT,asset TEXT,rt INTEGER,ts INTEGER,ord INTEGER,px REAL)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS tape_market ON tape(cid,h)")
    for spec in proof["files"]:
        if spec["role"] != "lean":
            continue
        name = spec["file"]
        done = {
            x[0]
            for x in db.execute(
                "SELECT ix FROM groups WHERE name=? AND h=? AND mode='blind_prints'",
                (name, h),
            )
        }
        if len(done) == spec["row_groups"]:
            continue
        pf = open_part(cache, h, spec)
        for i in range(pf.metadata.num_row_groups):
            if i in done:
                continue
            permitted(root)
            g = pf.metadata.row_group(i)
            with db:
                if compatible(stats(g, "event_type"), ["last_trade_price"]):
                    cache.wire.update(
                        stage="selecting_prints",
                        file=name,
                        source_hour=h,
                        row_group=i,
                        groups_total=pf.metadata.num_row_groups,
                    )
                    for batch in pf.iter_batches(
                        batch_size=4096,
                        row_groups=[i],
                        columns=[*COMMON, "price"],
                        use_threads=False,
                    ):
                        table = pa.Table.from_batches([batch])
                        select = table.filter(
                            pc.equal(
                                table["event_type"].cast(pa.string()),
                                "last_trade_price",
                            )
                        )
                        insert = []
                        for row in select.to_pylist():
                            ts = venue_ms(row["timestamp"])
                            rt = ts + row["recv_lag_ms"]
                            px = price(row["price"])
                            if (
                                px is None
                                or len(row["market"]) != 32
                                or len(row["asset_id"]) != 32
                            ):
                                raise ValueError("incomplete tape row")
                            if rt > central_start + HOUR + 800000:
                                continue
                            insert.append(
                                (
                                    h,
                                    "0x" + row["market"].hex(),
                                    str(int.from_bytes(row["asset_id"], "big")),
                                    rt,
                                    ts,
                                    row["row_ordinal"],
                                    px,
                                )
                            )
                        db.executemany(
                            "INSERT INTO tape VALUES (?,?,?,?,?,?,?)", insert
                        )
                db.execute(
                    "INSERT INTO groups VALUES(?,?,'blind_prints',?)", (name, h, i)
                )


def tape_rows(db, cid, tokens, h=None):
    select = "SELECT asset,rt,ts,ord,px FROM tape WHERE cid=?"
    params = [cid]
    if h is not None:
        select += " AND h=?"
        params.append(h)
    res = []
    for asset, rt, ts, ord_, px in db.execute(select, params):
        try:
            token = tokens.index(asset)
        except ValueError:
            raise ValueError(
                "Gamma and archived print token identities disagree"
            ) from None
        res.append(
            dict(kind="last_trade_price", token=token, rt=rt, ts=ts, ord=ord_, px=px)
        )
    return res


def decisions(db, cid, tokens, start):
    from .engine import moves

    prints = [
        (r["rt"], r["ts"], r["ord"], r["px"] if r["token"] == 0 else 1 - r["px"])
        for r in tape_rows(db, cid, tokens)
    ]
    return [
        (r["t0_ms"], d)
        for d in (5, 30)
        for r in moves(prints, start - HOUR + 300000, start + HOUR, d)
        if r["t0_ms"] >= start
    ]


def prospective(db, start):
    """Unknown token ordering preserves absolute deviations around the median."""
    ids = []
    for cid, assets in db.execute(
        "SELECT cid,group_concat(DISTINCT asset) FROM tape GROUP BY cid HAVING count(*)>=6"
    ):
        tokens = assets.split(",")
        if len(tokens) > 2 or decisions(db, cid, tokens, start):
            ids.append(cid)
    return ids
