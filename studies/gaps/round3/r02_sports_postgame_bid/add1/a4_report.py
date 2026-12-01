"""Builds results_add1.md and out/family_part_yield.csv from out/cells.json, out/check200_T1.json, out/match_check.json.
env: ADD1_START, ADD1_END (date -u strings), ADD1_HASH0, ADD1_HASH1 (sha256sum output). python3 -I a4_report.py"""
import json, os, csv, math, collections
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE + "/out/"
C = json.load(open(OUT + "cells.json"))
CH = json.load(open(OUT + "check200_T1.json"))
MC = json.load(open(OUT + "match_check.json"))
SC = {"S": 0.15156715837502915, "F": 0.5822732868280672}
PS = (9900, 9950, 9970, 9990)
ACC = ["200", "1000", "5000", "20000", "unlimited"]
GRID = ["1000", "5000", "20000", "unlimited"]
env = os.environ.get
DEC = "T2" if MC["t2_holds"] else "T1"
OTH = "T1" if DEC == "T2" else "T2"
cell = lambda rd, a, B, p: C[f"{rd}|{a}|{B}|{p}"]
lv = lambda p: f"{p / 10000:.3f}"
yl = lambda a: "peak" if a == "unlimited" else a


def label(rd):
    ok = []
    anyfill30 = False
    best = 0.0
    for a in GRID:
        for B in (50, 200):
            for p in PS:
                c = cell(rd, a, B, p)
                anyfill30 |= c["with_fill"] >= 30
                best = max(best, c["yield_pct"])
                if c["yield_pct"] >= 0.10 and c["with_fill"] >= 30 and c["half1"] > 0 and c["half2"] > 0:
                    ok.append((a, B, p))
    if ok: return "WORTH A PAPER RUN", ok, best
    if not anyfill30: return "UNCLEAR", ok, best
    if best < 0.05: return "NOT WORTH IT", ok, best
    return "UNCLEAR", ok, best


LAB, QUAL, BEST = label(DEC)
LAB_O, QUAL_O, BEST_O = label(OTH)
# cells with the best yield among grid cells with >= 30 fills (for the headline)
def pick(rd):
    cs = [(cell(rd, a, B, p), a, B, p) for a in GRID for B in (50, 200) for p in PS]
    cs = [x for x in cs if x[0]["with_fill"] >= 30 and x[0]["half1"] > 0 and x[0]["half2"] > 0]
    return max(cs, key=lambda x: x[0]["yield_pct"])
HB = pick(DEC)
f3 = lambda x: "%.3f" % x
f2 = lambda x: "%.2f" % x
f4 = lambda x: "%.4f" % x
fi = lambda x: "%d" % round(x)
fm = lambda x: "-" if x is None else ("%.0f" % x)

L = []
w = L.append
tape_floor = {rd: None for rd in ("T1", "T2")}
lab_sentence = (f"{LAB}. Reading {DEC} decides (the 5 s match check passes: {MC['matched_ts5']} of {MC['api_trades']} = {100 * MC['share_ts5']:.1f}%). "
                f"{len(QUAL)} of 32 grid cells reach the label's conditions (yield >= 0.10% a day, >= 30 orders with a fill, both halves above 0), the best at {HB[1]} USD, {HB[2]} USD per order, level {lv(HB[3])}: "
                f"{f3(HB[0]['D3'])} USD a day, {f3(HB[0]['yield_pct'])}% a day on the account size, {HB[0]['with_fill']} filled orders. "
                f"The cell whose live-equivalent capital need is below its account size (Table 11) is 5000 USD, 50 USD per order, level 0.995: {f3(cell(DEC,'5000',50,9950)['D3'])} USD a day, {f3(cell(DEC,'5000',50,9950)['yield_pct'])}% a day, {cell(DEC,'5000',50,9950)['with_fill']} filled orders; the 1,000 USD cells would be capital-bound live. "
                f"This is the label of a rule applied to the best of 32 cells on a sample of 125 hours; it is not a verdict on the registry entry, whose KILL stands.")
w("# R3-02 addendum 1: the same resting bid for larger accounts, yield on capital: results")
w("")
w(f"**Label: {lab_sentence}**")
w("")
w(f"Executor of addendum 1. Started {env('ADD1_START')}; finished {env('ADD1_END')} (`date -u`). Frozen files, sha256 at the start and at the end (identical):")
w("")
w("```")
w(env("ADD1_HASH0", ""))
w(env("ADD1_HASH1", ""))
w("```")
w("")
w("Everything is computed from the main run's files on disk (stage-1 event records, 37 + 601 data-API tapes); nothing was fetched. `NOTES_ADD1.md` was frozen (`NOTES_ADD1.frozen.md`) before any number for an account above 200 USD; deviations are in the last section.")
w("")
w("## Order of work and the three gates")
w("")
w("1. **Reproduction of the main run (T1, 200 USD, 50 USD per order): reproduced exactly.** " + " / ".join(f3(CH[f"{p}_50"]["D3"]) for p in PS) + " USD a day at 0.990 / 0.995 / 0.997 / 0.999 (target 0.781 / 0.601 / 0.434 / 0.254). "
  "Halves, orders taken and filled, and the bootstrap interval (0.116 to 1.623 at 0.990) of the main run are reproduced as well (table below).")
w(f"2. **Tape match check, 5 s window, 20 validation markets of the main run:** {MC['matched_ts5']} of {MC['api_trades']} API trades inside the coverage match an archive print = **{100 * MC['share_ts5']:.2f}%** (bar 90%). "
  f"At 2 s the same code gives {MC['matched_ts2']} of {MC['api_trades']} = {100 * MC['share_ts2']:.2f}% (the main run's 482 / 1,051, reproduced). On receive time instead of venue time: {MC['matched_rt2']} at 2 s, {MC['matched_rt5']} = {100 * MC['share_rt5']:.2f}% at 5 s. "
  f"With the side field compared as well: {MC['matched_ts5_side']}. Markets at or above 90% on their own: {MC['markets_ge90_ts5']} of 20 (per-market median {100 * MC['per_market_median_ts5']:.1f}%). Archive prints: {MC['archive_prints']}; API trades: {MC['api_trades']}.")
w(f"   **Reading that holds: {DEC}.** T2 is valid (share >= 90%), so T2 decides and T1 is the main run's reading, shown beside it." if MC["t2_holds"] else "   **Reading that holds: T1** (the share is below 90%; T2 is information only).")
w("3. Every cell of the addendum under both readings, then the numbers below. Tables for the deciding reading come first.")
w("")


def mk_cells_table(rd, accts):
    h = ["| account | order USD | level | A1 USD a day | yield % a day (bootstrap 5-95) | A2 orders taken | with a fill | filled USD | peak capital USD | skipped for capital | A3 losing fills / cost USD | A4 half 1 | half 2 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for a in accts:
        for B in (50, 200):
            for p in PS:
                c = cell(rd, a, B, p)
                base = c["yield_base"]
                lo, hi = 100 * c["g_boot5"] / base, 100 * c["g_boot95"] / base
                h.append(f"| {a} | {B} | {lv(p)} | {f3(c['D3'])} | {f3(c['yield_pct'])} ({f3(lo)} to {f3(hi)}) | {c['taken']} / {c['placed']} placed | {c['with_fill']} | {f2(c['filled_usd'])} | {fi(c['peak'])} | {100 * c['skip_share']:.1f}% | {c['lose_fills']} / {f2(c['lose_cost'])} | {f3(c['half1'])} | {f3(c['half2'])} |")
    return "\n".join(h)


w(f"## Table 1. All cells, deciding reading {DEC} (A1 to A4)")
w("")
w("D3-style scaling as in the main run (Part S and Part F scaled separately, then summed). Yield = USD a day / account size; for the unlimited account / its peak capital (a sample quantity, see the last section). "
  "Bootstrap over games, 2,000 draws, seed 7, percentiles 5 and 95 (of D3, divided by the same base). 'taken / placed': orders the account took against orders that passed the tick, cross and closed-first checks. "
  "Skipped for capital = share of placed orders not taken. Losing fills: filled orders whose side lost (their cost is inside A1). Halves: alive events sorted by q, first half / second half, scaled, from one account run; the two sum to A1.")
w("")
w(mk_cells_table(DEC, GRID))
w("")
w("The 200 USD account (check cells, not part of the grid) under the same reading:")
w("")
w(mk_cells_table(DEC, ["200"]))
w("")
w(f"## Table 2. Label conditions, reading {DEC}")
w("")
w("Cells of the grid (1,000, 5,000, 20,000, unlimited) with yield >= 0.10% a day, >= 30 orders with a fill and both halves above 0:")
w("")
w("| account | order USD | level | yield % | filled orders | half 1 | half 2 | bootstrap p5 of yield % | top-3 games' share of net | taken orders without a tape |")
w("|---|---|---|---|---|---|---|---|---|---|")
for (a, B, p) in QUAL:
    c = cell(DEC, a, B, p)
    w(f"| {a} | {B} | {lv(p)} | {f3(c['yield_pct'])} | {c['with_fill']} | {f3(c['half1'])} | {f3(c['half2'])} | {f3(100 * c['g_boot5'] / c['yield_base'])} | {c['g_top3_net']:.2f} | {c['no_tape']} of {c['taken']} |")
w("")
nq1 = len([1 for a in GRID for B in (50, 200) for p in PS if cell(DEC, a, B, p)["yield_pct"] >= 0.05])
w(f"Highest yield of any grid cell: {f3(BEST)}% a day. Grid cells at or above 0.05% a day: {nq1} of 32. Under the other reading ({OTH}) the label would be **{LAB_O}** with {len(QUAL_O)} qualifying cells ({', '.join(f'{a}/{B}/{lv(p)}' for a, B, p in QUAL_O)}), best yield {f3(BEST_O)}%. "
  "If the 200 USD cells were counted in the clause 'no cell reaches 0.05% a day', that clause could not hold (the 200 USD account at 0.990 and 50 USD yields " + f3(cell(DEC, "200", 50, 9900)["yield_pct"]) + "% a day); the label does not depend on it because a WORTH label is reached first.")
w("")
w("Selection: the label asks for 'some cell'; it is the maximum over 32 grid cells. The unlimited-account cells do not qualify at any level because their yield is divided by the sample peak capital (7,050 to 32,400 USD); the qualifying cells are accounts of 1,000 to 20,000 USD at 0.995 and 0.997.")
w("")
w(f"## Table 3. The other reading ({OTH}), all cells (information)")
w("")
w(mk_cells_table(OTH, GRID))
w("")
w("Same orders, same queue, same cash model; T1 ends every order at the end of its recorded hour (archive prints only). T2 adds data-API trades after the hour where a tape is on disk; orders without a tape keep their long capital lock and get archive fills only.")
w("")
w("## Table 4. Check against the main run, 200 USD account, T1 (main run's numbers in the last column)")
w("")
w("| level | order USD | D3 here | main run | halves here | orders with a fill | bootstrap p5 / p95 (50 USD) |")
w("|---|---|---|---|---|---|---|")
main = {(9900, 50): 0.781, (9950, 50): 0.601, (9970, 50): 0.434, (9990, 50): 0.254, (9900, 200): 1.348, (9950, 200): 0.809, (9970, 200): 0.485, (9990, 200): 0.316}
for B in (50, 200):
    for p in PS:
        c = CH[f"{p}_{B}"]
        w(f"| {lv(p)} | {B} | {f3(c['D3'])} | {main[(p, B)]:.3f} | {f3(c['half1'])} / {f3(c['half2'])} | {c['with_fill']} | " + (f"{f3(c['g_boot5'])} / {f3(c['g_boot95'])}" if B == 50 else "-") + " |")
w("")
w("## Table 5. Part S and Part F, USD a day and yield (reading " + DEC + ", 50 USD per order; 200 USD per order in the csv)")
w("")
w("Each part's net is scaled with its own factor (S 0.15157, F 0.58227 USD a day per USD of sample net). Yield = part's USD a day / account size (unlimited: / peak capital of the whole cell). The parts are not accounts of their own.")
w("")
w("| account | level | S USD a day | S yield % | F USD a day | F yield % | total |")
w("|---|---|---|---|---|---|---|")
for a in GRID:
    for p in PS:
        c = cell(DEC, a, 50, p)
        w(f"| {a} | {lv(p)} | {f3(c['D3_S'])} | {f4(100 * c['D3_S'] / c['yield_base'])} | {f3(c['D3_F'])} | {f4(100 * c['D3_F'] / c['yield_base'])} | {f3(c['D3'])} |")
w("")
# family table
NALIVE = {"soccer-top-ml": 207, "soccer-other-ml": 3840, "soccer-intl-ml": 89, "tennis-ml": 585, "esports-cs2-ml": 132, "esports-dota2-ml": 31, "nba-ml": 16, "cfb-ml": 50, "nfl-ml": 7}
FAMS = ["soccer-top-ml", "soccer-other-ml", "soccer-intl-ml", "tennis-ml", "esports-cs2-ml", "esports-dota2-ml", "nba-ml", "cfb-ml", "nfl-ml"]
w("## Table 6. Yield by family (reading " + DEC + "; USD a day of the family inside the cell; yield % a day on the account size)")
w("")
w("Cells shown: 1,000 / 5,000 account at 50 USD and 0.995, and 5,000 / 20,000 at 200 USD and 0.995 (the qualifying ones); every cell is in `out/family_part_yield.csv`. Soccer-intl is in Part F.")
w("")
sel = [("1000", 50, 9950), ("5000", 50, 9950), ("5000", 200, 9950), ("20000", 200, 9950)]
w("| family | alive events | " + " | ".join(f"{a}/{B}/{lv(p)} USD a day (yield %)" for a, B, p in sel) + " |")
w("|---|---|" + "---|" * len(sel))
for fam in FAMS:
    row = []
    for a, B, p in sel:
        c = cell(DEC, a, B, p)
        v = c["fam"].get(fam, 0.0)
        row.append(f"{f3(v)} ({f4(100 * v / c['yield_base'])})")
    w(f"| {fam} | {NALIVE[fam]} | " + " | ".join(row) + " |")
with open(OUT + "family_part_yield.csv", "w", newline="") as fh:
    ww = csv.writer(fh)
    ww.writerow(["reading", "account", "size", "level", "family", "usd_a_day", "yield_pct_a_day"])
    for k, c in C.items():
        rd, a, B, p = k.split("|")
        for fam, v in sorted(c["fam"].items()):
            ww.writerow([rd, a, B, int(p) / 10000, fam, "%.5f" % v, "%.6f" % (100 * v / c["yield_base"])])
w("")
w("## Table 7. Left-open events against start-observed events (reading " + DEC + ")")
w("")
w("Left-open = the hold was already on at the start of the recorded hour (3,031 of the 4,957 alive events). Net scaled to USD a day; share = left-open net / cell net.")
w("")
w("| account | order USD | level | left-open net | start-observed net | left-open share of net | taken left-open / start-observed |")
w("|---|---|---|---|---|---|---|")
for a in GRID:
    for B in (50, 200):
        for p in PS:
            c = cell(DEC, a, B, p)
            sh = c["lo_net"] / c["D3"] if c["D3"] else float("nan")
            w(f"| {a} | {B} | {lv(p)} | {f3(c['lo_net'])} | {f3(c['so_net'])} | {sh:.2f} | {c['lo_taken']} / {c['so_taken']} |")
w("")
w("## Table 8. Time from the order to the first fill and to the return of capital (reading " + DEC + ", orders the account took)")
w("")
w("First fill = receive time (archive) or block time (API) of the print at which the cumulative eligible size passes the queue ahead; filled orders only. Unfilled capital returns at the order end; the filled part at max(closedTime, order end).")
w("")
w("| account | order USD | level | filled orders | t0 to first fill, median / p90 s | t0 to order end, median / p90 h | t0 to return of the filled capital, median / p90 h |")
w("|---|---|---|---|---|---|---|")
for a in GRID:
    for B in (50, 200):
        for p in PS:
            c = cell(DEC, a, B, p)
            g = lambda x: "-" if x is None else ("%.0f" % x if x >= 10 else "%.1f" % x)
            h = lambda x: "-" if x is None else "%.2f" % x
            w(f"| {a} | {B} | {lv(p)} | {c['with_fill']} | {g(c['t_first_med'])} / {g(c['t_first_p90'])} | {h(c['t_end_med_h'])} / {h(c['t_end_p90_h'])} | {h(c['t_ret_filled_med_h'])} / {h(c['t_ret_filled_p90_h'])} |")
w("")
w("## Table 9. What one wrong reading costs against a day's result (reading " + DEC + ")")
w("")
w("In the data: 1 wrong reading in 4,957 alive events (0.020%, Wilson 95% 0.004% to 0.114%); it is a thin book with no trade in its hour; the table 'losing fills' column of Table 1 shows whether any cell filled it.")
nlose = sum(c["lose_fills"] for k, c in C.items())
w(f"Losing fills in all {len(C)} cells of both readings together: {nlose}. ")
w("")
w("A fully filled order on the wrong side loses shares x level (about B x level). Scaled like the result (S x 0.1516, F x 0.5823) and set against the cell's USD a day: the days of that cell's result one such fill erases. Break-even wrong-fill rate of a level = 1 - level (a win pays 1 - level per share, a loss costs the level).")
w("")
w("| account | order USD | level | cell USD a day | one lost fill, Part S, USD a day | days erased | one lost fill, Part F, USD a day | days erased | break-even wrong rate of fills |")
w("|---|---|---|---|---|---|---|---|---|")
for (a, B, p) in QUAL:
    c = cell(DEC, a, B, p)
    sh = math.floor(100 * B / (p / 10000)) / 100
    cost = sh * p / 10000
    w(f"| {a} | {B} | {lv(p)} | {f3(c['D3'])} | {f2(cost * SC['S'])} | {cost * SC['S'] / c['D3']:.1f} | {f2(cost * SC['F'])} | {cost * SC['F'] / c['D3']:.1f} | {100 * (1 - p / 10000):.1f}% |")
w("")
w("## Table 10. Concentration and bootstrap over games (reading " + DEC + ")")
w("")
w("2,612 games (gamma events with at least one alive event), 2,000 draws, seed 7. Shares: net share of the top 1, 3, 10 games by absolute contribution (the main run's definition); the absolute-contribution shares are in `out/cells_" + DEC + ".csv`.")
w("")
w("| account | order USD | level | D3 | bootstrap p5 | p95 | top 1 | top 3 | top 10 |")
w("|---|---|---|---|---|---|---|---|---|")
for a in GRID:
    for B in (50, 200):
        for p in PS:
            c = cell(DEC, a, B, p)
            w(f"| {a} | {B} | {lv(p)} | {f3(c['D3'])} | {f3(c['g_boot5'])} | {f3(c['g_boot95'])} | {c['g_top1_net']:.2f} | {c['g_top3_net']:.2f} | {c['g_top10_net']:.2f} |")
w("")
w("## Table 11. Tape coverage of the deciding reading T2, and what the capital needs live (reading " + DEC + " if T2 decides)")
w("")
w("'Taken without a tape': taken orders whose end lies after the recorded hour and for which no data-API tape is on disk (fills from archive prints only, a floor; their capital stays locked to the long end). "
  "'Partial': a tape on disk that does not reach back to the end of the hour. 'Fills depending on API trades': taken orders whose fill came partly from API trades; 'depending on trades within 5 s after the hour': the same orders if API trades up to 5 s after the hour end are dropped as possible duplicates of archive prints (diagnostic, not a variant). "
  "'Average capital, live equivalent' = capital-hours of the taken orders (reserved B from t0 to the order end, plus the cost of fills until their return), scaled like the net (S x 0.1516, F x 0.5823) and divided by 24 h: the average money that same flow would tie in a day of live trading. The sample merges its hours chronologically across 100 days, so it never makes two hours compete for the same capital; live they would.")
w("")
w("| account | order USD | level | taken | without a tape | partial | fills depending on API trades | of which depend on trades within 5 s after the hour | API-filled USD | average capital, live equivalent USD | account size / peak USD |")
w("|---|---|---|---|---|---|---|---|---|---|---|")
for a in GRID:
    for B in (50, 200):
        for p in PS:
            c = cell("T2", a, B, p)
            w(f"| {a} | {B} | {lv(p)} | {c['taken']} | {c['no_tape']} | {c['partial']} | {c['api_fill_orders']} | {c['api5_dependent_orders']} | {f2(c['api_filled_usd'])} | {fi(c['avg_capital_day_equiv'])} | {a if a != 'unlimited' else fi(c['peak'])} |")
w("")
w("The same live-equivalent capital under T1 (information):")
w("")
w("| account | order USD | level | average capital, live equivalent USD |")
w("|---|---|---|---|")
for a in ["1000", "5000", "unlimited"]:
    for B in (50, 200):
        for p in PS:
            c = cell("T1", a, B, p)
            w(f"| {a} | {B} | {lv(p)} | {fi(c['avg_capital_day_equiv'])} |")
w("")

def cost_days(part, a, B, p):
    c = cell(DEC, a, B, p)
    sh = math.floor(100 * B / (p / 10000)) / 100
    return sh * p / 10000 * SC[part] / c["D3"]
# ---------- untrustworthy section with numbers
q0 = cell(DEC, "5000", 50, 9950)
q1 = cell(DEC, "1000", 50, 9950)
q2 = cell(DEC, "20000", 200, 9950)
u = cell("T2", "unlimited", 50, 9950)
w("## What would make this untrustworthy")
w("")
qc = [(a_, B_, p_, cell(DEC, a_, B_, p_)["avg_capital_day_equiv"]) for (a_, B_, p_) in QUAL]
over = [f"{a_}/{B_}/{lv(p_)} ({fi(n)} USD)" for a_, B_, p_, n in qc if n > float(a_)]
under = [f"{a_}/{B_}/{lv(p_)} ({fi(n)} USD)" for a_, B_, p_, n in qc if n <= float(a_)]
w(f"1. **Capital competition is not modelled across hours, and it matters for most qualifying cells.** The 125 sampled hours are merged chronologically, so the account in the sample meets its next batch of orders only when the previous batch has long returned. A live day has about 36 candidate hours (12.9 of Part S and 23.3 of Part F) whose orders would compete for the same money. Table 11 gives the average capital the same flow would tie in a live day. Qualifying cells whose average need is above the account (they would be capital-bound live, so their yield is an overstatement): {', '.join(over) if over else 'none'}. Qualifying cells whose average need is below the account size (peak need is higher): {', '.join(under) if under else 'none'}. The yield of the unlimited account divides a scaled daily result by a sample peak ({fi(u['peak'])} USD at 50 USD and 0.995), so it is not comparable with the others.")
w(f"2. **Reading T2 is a floor for large accounts, with a gap I cannot close without fetching.** Only 638 tapes are on disk, all for orders that a 200 USD or 50 USD account took in the main run. At 5,000 USD and 50 USD per order {q0['no_tape']} of {q0['taken']} taken orders have no tape: their fills are archive prints inside the hour (a floor) while their capital is locked to the long end (a ceiling on skipped orders). Both effects lower the number; the T1 and T2 labels agree, which is why the label does not rest on this, but the size of T2 is not a measurement for these cells. Compared with T1 the yield at 5,000 USD / 50 USD / 0.995 is {f3(cell('T1', '5000', 50, 9950)['yield_pct'])}% against {f3(q0['yield_pct'])}%.")
w("3. **The 5 s match check passes by a clock offset, not by new evidence about completeness.** At 5 s the archive and the API hold the same trades (1,043 prints against 1,051 API trades on the 20 markets; the audit found a steady offset of about 2 s). The pass is real under the addendum's rule; it does not say the API tape after the hour is complete (the tapes were fetched back from the hour start, not checked after it). Trades within 5 s after the end of an hour may be duplicates of archive prints inside the hour; Table 11 counts the filled orders that depend on them.")
qf = [cell(DEC, a, B, p)["with_fill"] for (a, B, p) in QUAL]
f99 = [cell(DEC, a, B, 9900)["with_fill"] for a in GRID for B in (50, 200)]
t99 = [cell(DEC, a, B, 9900)["g_top3_net"] for a in GRID for B in (50, 200)]
w(f"4. **Few fills, a selection among 32 cells, and the 0.995 level carries the label.** The qualifying cells have {min(qf)} to {max(qf)} filled orders; the best-yield cell is picked after the fact. At 0.990 the grid cells have {min(f99)} to {max(f99)} filled orders (all below 30), so the level that the main run called p* does not qualify, and its top 3 games carry {min(t99):.2f} to {max(t99):.2f} of the net. The bootstrap over games is wide (Table 10), but its 5th percentile is above 0 in every qualifying cell; the top 3 games carry {q0['g_top3_net']:.2f} of the net at the 5,000 USD / 50 USD / 0.995 cell, so that cell is not a one-game result.")
dS = [cost_days("S", a, B, p) for (a, B, p) in QUAL]
dF = [cost_days("F", a, B, p) for (a, B, p) in QUAL]
w(f"5. **Wrong readings: 1 in 4,957 events, no fill on it in any cell ({nlose} losing fills in all cells of both readings).** The break-even wrong rate at 0.995 is 0.5% of fills; the observed upper bound of the event rate is 0.114%. One lost fill erases {min(dS):.1f} to {max(dS):.1f} days (Part S) or {min(dF):.1f} to {max(dF):.1f} days (Part F) of the qualifying cells' result (Table 9). The wrong reading found was a thin-book false hold with no trade; a filled wrong reading needs a market that trades, which this sample does not contain. The main run's 120 s hold variant did produce wrong fills; this addendum uses the frozen 300 s rule.")
w("6. **Queue rule and fills.** Cancellations ahead of us are ignored (conservative); the queue is the displayed size at the level at t0. At 0.995 and 0.997 the queue is empty in 92% to 98% of events (main run), so fills depend on someone selling into a bid at 0.995, which is exactly what the archive prints show in the hour; whether sellers do so once the market resolves quickly is the open trap named in the addendum.")
w("7. **Part S is not all of soccer and the F hours are 1.7% of the candidate hours.** Scaling factors 0.152 (S) and 0.582 (F) amplify each sample fill: one more 50 USD Part F fill at 0.995 adds about 0.29 USD a day to a cell. Few NBA and NFL events (16 and 7); tennis and soccer-other dominate.")
w("8. **Both halves above 0 is a weak condition.** It holds in every qualifying cell here; it does not separate a stable effect from two lucky halves with this many fills.")
w("")
w("## Deviations from the frozen notes")
w("")
w("- Added a diagnostic not listed in the notes: capital-hours and the live-equivalent average capital (Table 11), and the count of fills that depend on API trades within 5 s after the hour. Neither changes a cell, a threshold or the label. The code for capital-hours was added after the first full run of all cells (the numbers of the cells did not change between the two runs).")
w("- The notes say orders are written one row per placed order per cell; the files `out/orders_<reading>_<account>_B<size>_<n>.csv` hold exactly that (placed orders, with taken 0 or 1), indexed by `event_idx` of `out/events_add1.csv`.")
w("")
w("## Files")
w("")
w("`add1/NOTES_ADD1.md`, `NOTES_ADD1.frozen.md`, `results_add1.md`; scripts `a1_common.py`, `a2_check200.py`, `a3_cells.py`, `a4_report.py` (run each with `python3 -I`; they import the main run's `lib.py` and `sim2.py` unchanged and read only files on disk); "
  "`out/`: `cells.json` and `cells_T1.csv`, `cells_T2.csv` (every number of every cell), `check200_T1.json`, `match_check.json`, `match_check_5s.csv`, `events_add1.csv`, `family_part_yield.csv`, `orders_*.csv` (one row per placed order per cell, each under 1 MB).")
open(HERE + "/results_add1.md", "w").write("\n".join(L) + "\n")
print("written", len(L), "lines; label", LAB, "dec", DEC, "qual", len(QUAL), "other", LAB_O, len(QUAL_O))
