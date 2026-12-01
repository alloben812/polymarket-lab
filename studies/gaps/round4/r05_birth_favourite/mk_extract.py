"""Builds s2_extract.py of R4-05 from R4-04's final s2_extract.py: output paths and the hour list are changed (the hour list is a command-line
argument, as in R4-04), and ONE block is added (marked 'R4-05 ADDITION'): the trigger engine and the book snapshots that Rule F and the
mirror rules G and H need. Nothing of the replay, the marks series, the memory handling or the file reading is changed.
Run once: python3 -I mk_extract.py"""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
R4 = (_REPO + "/studies/gaps/round4/r04_first_takers/s2_extract.py")
s = open(R4).read()
def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (old, s.count(old))
    s = s.replace(old, new)

rep('"""R4-04 extraction pass:', '"""R4-05 extraction pass (R4-04 final pass + trigger engine and book snapshots, see mk_extract.py):')
rep('OUT = f"{ROOT}/data/round4_r04_first_takers"', 'OUT = f"{ROOT}/data/round4_r05_birth_favourite"')
# ---- constants and loader
rep('''DEPTH_AGE = 1 * H
''', '''DEPTH_AGE = 1 * H
# ---- R4-05 ADDITION: constants -------------------------------------------------------------------------
W0 = int(dt.datetime(2026, 11, 25, 2, tzinfo=dt.timezone.utc).timestamp() * 1000)     # birth window [W0, W1)
W1 = int(dt.datetime(2026, 11, 28, 18, tzinfo=dt.timezone.utc).timestamp() * 1000)
RECORD_END = int(dt.datetime(2026, 11, 30, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
CREATED = {}
DELAYS_F = (5000, 60000, 300000)      # entry delays after the trigger (ms); 60 s decides, 5 s and 300 s are sensitivities
DELAYS_G = (60000,)
SNAP_AGE = 24 * H                     # exit 24 h after the entry moment
''')
# ---- state: per-file prelude (before the event loop)
rep('''    seen_depth = st["depth_seen"]
    pre100, pre1000 = {}, {}
    NEV = len(Et)
''', '''    seen_depth = st["depth_seen"]
    pre100, pre1000 = {}, {}
    NEV = len(Et)
    # ---- R4-05 ADDITION: snapshot queue of this file ---------------------------------------------------
    last_upd, last_trade, trig = st["last_upd"], st["last_trade"], st["trig"]
    lh, keep_pending = [], []
    for e in st["snap_pending"]:
        (lh if e[2] in mk_lookup else keep_pending).append(e)
    st["snap_pending"] = keep_pending
    heapq.heapify(lh)
    snap_rows, trig_rows = [], []
    def snap_row(e, due_state_note=0):
        due, _sq, mb_, kind, d, phase = e
        cn = st["canon"].get(mb_)
        bk_ = books_st.get(cn) if cn is not None else None
        if bk_ is None:
            bids_, asks_ = [], []
        else:
            bids_ = sorted(bk_[0].items(), key=lambda x: -x[0]); asks_ = sorted(bk_[1].items())
        return (mb_, kind, d, phase, due, cn, [x[0] for x in bids_], [x[1] for x in bids_], [x[0] for x in asks_], [x[1] for x in asks_],
                last_upd.get(cn, -1) if cn is not None else -1, last_trade.get(mb_, -1), due_state_note)
    def take_snaps(t_next):
        # the book displayed at the due moment = the state after every event with time <= due; taken before the first event with time > due
        while lh and lh[0][0] < t_next:
            snap_rows.append(snap_row(heapq.heappop(lh)))
''')
# ---- in-loop: take snapshots before applying an event
rep('''          if t >= next_grid:
              emit(next_grid)
              next_grid = (t // GRID + 1) * GRID
          ma = Eml[i]; key = Eal[i]; k = Ekl[i]
          mb = inv_m[ma]
''', '''          if t >= next_grid:
              emit(next_grid)
              next_grid = (t // GRID + 1) * GRID
          if lh and lh[0][0] < t:
              take_snaps(t)
          ma = Eml[i]; key = Eal[i]; k = Ekl[i]
          mb = inv_m[ma]
''')
# ---- trigger engine on the real print (kind 1)
rep('''                  tr_rows.append((mb, inv_a[key], cn, t, Eyl[i], Ezl[i], int(Exl[i]), p100[0], p100[1], p100[2], p100[3], p1000[0], p1000[1]))
''', '''                  tr_rows.append((mb, inv_a[key], cn, t, Eyl[i], Ezl[i], int(Exl[i]), p100[0], p100[1], p100[2], p100[3], p1000[0], p1000[1]))
                  # ---- R4-05 ADDITION: trigger engine (taker buys only; births only; replayed markets only) ----
                  if Exl[i] == 1.0:
                      cr = CREATED.get(mb)
                      if cr is not None and W0 <= cr < W1 and mb in cset_rep and 0 <= t - cr < 6 * H:
                          fs_ = st["first_seen"].get(mb)
                          if fs_ is not None and -300000 <= fs_ - cr <= H:
                              p_ = Eyl[i]
                              tg = trig.get(mb)
                              kind_ = None
                              if 0.70 - 1e-9 <= p_ <= 0.90 + 1e-9 and (tg is None or "F" not in tg):
                                  kind_ = "F"
                              elif p_ < 0.30 - 1e-9 and (tg is None or "G" not in tg):
                                  kind_ = "G"
                              if kind_ is not None:
                                  trig.setdefault(mb, {})[kind_] = t
                                  trig_rows.append((mb, kind_, t, inv_a[key], p_, Ezl[i], cr))
                                  for d_ in (DELAYS_F if kind_ == "F" else DELAYS_G):
                                      for ph_, off_ in ((0, 0), (1, SNAP_AGE)):
                                          st["seq"] += 1
                                          heapq.heappush(lh, (t + d_ + off_, st["seq"], mb, kind_, d_, ph_))
                  last_trade[mb] = t
''')
# ---- last book update per asset
rep('''          if k == 2:
              d = bk[0] if Exl[i] else bk[1]
''', '''          last_upd[akey] = t
          if k == 2:
              d = bk[0] if Exl[i] else bk[1]
''')
# ---- end of the event loop: leftovers go back to the global queue, outputs
rep('''    emit(next_grid)
    # write
    out["tr"] = tr_rows; out["mid"] = mid_rows; out["dep"] = dep_rows; out["fs_new"] = fs_new
''', '''    emit(next_grid)
    st["snap_pending"].extend(lh)       # R4-05 ADDITION
    out["snap"] = snap_rows; out["trig"] = trig_rows
    # write
    out["tr"] = tr_rows; out["mid"] = mid_rows; out["dep"] = dep_rows; out["fs_new"] = fs_new
''')
# ---- merging per-file outputs in main
rep('''for k_ in ("tr", "mid", "dep"): out.setdefault(k_, []).extend(ob.get(k_, []))''', '''for k_ in ("tr", "mid", "dep", "snap", "trig"): out.setdefault(k_, []).extend(ob.get(k_, []))''')
rep('''            for k in ("tr", "mid", "dep"):
                out_all[k] += out.get(k, [])''', '''            for k in ("tr", "mid", "dep", "snap", "trig"):
                out_all[k] += out.get(k, [])''')
rep('''out_all = {"tr": [], "mid": [], "dep": [],''', '''out_all = {"tr": [], "mid": [], "dep": [], "snap": [], "trig": [],''')
# ---- default state
rep('''st = {"first_seen": {}, "canon": {}, "books": {}, "depth_heap": [], "last_adj": {}, "depth_seen": set(), "done": []}''',
    '''st = {"first_seen": {}, "canon": {}, "books": {}, "depth_heap": [], "last_adj": {}, "depth_seen": set(), "done": [],
              "last_upd": {}, "last_trade": {}, "trig": {}, "snap_pending": [], "seq": 0}''')
# ---- load created times (gamma, R4-04 copy + esports) in main
rep('''    cset_rep = {bytes.fromhex(x[2:]) for x, k in zip(c["cid"], c["klass"]) if k in ("other", "esports")}
''', '''    cset_rep = {bytes.fromhex(x[2:]) for x, k in zip(c["cid"], c["klass"]) if k in ("other", "esports")}
    # ---- R4-05 ADDITION: creation times from the public market records (R4-04's copy, plus the esports records requested for this test)
    for fn in ("gamma_births_r04.jsonl", "gamma_esports.jsonl"):
        if os.path.exists(f"{OUT}/{fn}"):
            for ln in open(f"{OUT}/{fn}"):
                r = json.loads(ln)
                if r.get("createdAt"):
                    CREATED[bytes.fromhex(r["cid"][2:])] = int(dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")).timestamp() * 1000)
    print("created times loaded", len(CREATED), flush=True)
''')
# ---- finalizer for the last hour + write_hour additions
rep('''        # retire books of markets older than the window (free memory)
''', '''        # ---- R4-05 ADDITION: after the last hour, snapshots still pending whose due moment lies inside the record are taken from the final state
        if tag == last:
            fin, rest = [], []
            for e in st["snap_pending"]:
                (fin if e[0] <= RECORD_END else rest).append(e)
            for e in fin:
                mb_ = e[2]; cn = st["canon"].get(mb_); bk_ = st["books"].get(cn) if cn is not None else None
                bids_ = sorted(bk_[0].items(), key=lambda x: -x[0]) if bk_ else []; asks_ = sorted(bk_[1].items()) if bk_ else []
                out_all["snap"].append((mb_, e[3], e[4], e[5], e[0], cn, [x[0] for x in bids_], [x[1] for x in bids_], [x[0] for x in asks_], [x[1] for x in asks_],
                                        st["last_upd"].get(cn, -1) if cn is not None else -1, st["last_trade"].get(mb_, -1), 1))
            st["snap_pending"] = rest
            stats["final_snaps"] = len(fin); stats["pending_after_record"] = len(rest)
        # retire books of markets older than the window (free memory)
''')
rep('''            st["books"].pop(a, None); st["last_adj"].pop(a, None)''', '''            st["books"].pop(a, None); st["last_adj"].pop(a, None); st["last_upd"].pop(a, None)''')
rep('''    fs = out_all["fs_new"]
    pq.write_table(''', '''    sn = out_all["snap"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in sn], "kind": [r[1] for r in sn], "delay_ms": pa.array([r[2] for r in sn], pa.int32()),
                             "phase": pa.array([r[3] for r in sn], pa.int8()), "due": pa.array([r[4] for r in sn], pa.int64()),
                             "canon": [r[5].hex() if r[5] else None for r in sn],
                             "bid_p": pa.array([r[6] for r in sn], pa.list_(pa.float64())), "bid_s": pa.array([r[7] for r in sn], pa.list_(pa.float64())),
                             "ask_p": pa.array([r[8] for r in sn], pa.list_(pa.float64())), "ask_s": pa.array([r[9] for r in sn], pa.list_(pa.float64())),
                             "last_upd": pa.array([r[10] for r in sn], pa.int64()), "last_trade": pa.array([r[11] for r in sn], pa.int64()),
                             "finalized": pa.array([r[12] for r in sn], pa.int8())}), f"{HR}/{tag}.snap.parquet")
    tg = out_all["trig"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in tg], "kind": [r[1] for r in tg], "t": pa.array([r[2] for r in tg], pa.int64()),
                             "asset": [r[3].hex() for r in tg], "price": pa.array([r[4] for r in tg], pa.float64()),
                             "size": pa.array([r[5] for r in tg], pa.float64()), "created_ms": pa.array([r[6] for r in tg], pa.int64())}), f"{HR}/{tag}.trig.parquet")
    fs = out_all["fs_new"]
    pq.write_table(''')
# memory: the esports file (2.5-3.6 million candidate rows an hour) peaked at 2.26 GB resident (30 s samples) in the first run, so it is processed in 2 market batches like weather
rep('K = 4 if cat == "weather" else 1', 'K = 4 if cat == "weather" else (2 if cat == "esports" else 1)')
open((_REPO + "/studies/gaps/round4/r05_birth_favourite/s2_extract.py"), "w").write(s)
print("written", len(s))
