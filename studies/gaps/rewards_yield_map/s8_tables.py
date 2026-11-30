"""Markdown tables for results.md from out/*.csv|json. usage: python3 -I s8_tables.py > out/tables.md"""
import json, sys
import pandas as pd
RES = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
V = json.load(open(RES + "/verdict.json"))
ch = V["chosen"]; chO = ch[:-1] + "O"


def f(x, n=2):
    try:
        if x != x:
            return "n/a"
        return f"{x:,.{n}f}"
    except Exception:
        return str(x)


S = pd.read_csv(RES + "/variants.csv")
print("### Variants (all universe market-days of the period; net = reward after the 1-USD rule + fill result)\n")
print("| variant | period | market-days | quoted | reward/md USD | fill result/md USD | net/md USD | t (event) | net per capital-day | fills | markout 5/30/120 min, settle-or-end (USD/share) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for _, r in S.iterrows():
    print(f"| {r.variant} | {r.period} | {r.market_days} | {r.quoted_market_days} | {f(r.reward_per_md)} | {f(r.fill_result_per_md)} | {f(r.net_per_md)} | {f(r.t_event)} | "
          f"{f(r.net_per_capday, 4)} | {r.fills} | {f(r.get('m5_ps'), 4)} / {f(r.get('m30_ps'), 4)} / {f(r.get('m120_ps'), 4)} / {f(r.get('settle_or_end_ps'), 4)} |")
print()
for col, title in (("fam", "Family"), ("rate_class", "Rate class (USD/day)"), ("vol_class", "24-hour volume class (USD)"),
                   ("msz_class", "Minimum size (shares)"), ("quiet_pool", "Quiet pool (rate >= 100, volume < 5,000)")):
    for lab in ("all", "choice", "report"):
        try:
            T = pd.read_csv(f"{RES}/map_{col}_{lab}.csv")
        except Exception:
            continue
        T = T.sort_values("pool_per_day_usd", ascending=False)
        print(f"### {title}, period {lab}\n")
        print(f"| {col} | markets | md | pool/day USD | comp. score (median) | share C / C' (median) | reward of min quote C / C' per md ({ch}) | md under 1 USD | fills/md | markout 5/30/120/settle ({ch}) | net/md {ch} (t) | net/md {chO} (t) | net/md k0P / k1P / k2P / halfP | net/md k0O / k1O / k2O / halfO |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for _, r in T.iterrows():
            print(f"| {r[col]} | {r.markets} | {r.market_days} | {f(r.pool_per_day_usd, 0)} | {f(r.comp_score_median, 0)} | {f(r.share_C_median, 3)} / {f(r.share_Cprime_median, 3)} | "
                  f"{f(r[f'reward_C_per_md__{ch}'])} / {f(r[f'reward_Cprime_per_md__{ch}'])} | {f(r[f'share_md_under_1usd__{ch}'], 2)} | {f(r[f'fills_per_md__{ch}'], 1)} | "
                  f"{f(r[f'm5_ps__{ch}'], 3)} / {f(r[f'm30_ps__{ch}'], 3)} / {f(r[f'm120_ps__{ch}'], 3)} / {f(r[f'settle_or_end_ps__{ch}'], 3)} | "
                  f"{f(r[f'net_per_md__{ch}'])} ({f(r[f't__{ch}'], 1)}) | {f(r[f'net_per_md__{chO}'])} ({f(r[f't__{chO}'], 1)}) | "
                  + " / ".join(f(r[f'net_per_md__{v}']) for v in ("k0P", "k1P", "k2P", "halfP")) + " | "
                  + " / ".join(f(r[f'net_per_md__{v}']) for v in ("k0O", "k1O", "k2O", "halfO")) + " |")
        print()
T = pd.read_csv(RES + "/top20_choice.csv", index_col=0)
print(f"### 20 markets with the highest net per capital-day in the choice period ({ch}) and their reporting period\n")
print("| market | family | choice net USD | choice capital-days | net per capital-day | report md | report reward USD | report fill result USD | report net USD |")
print("|---|---|---|---|---|---|---|---|---|")
for ci, r in T.iterrows():
    print(f"| {r.question} | {r.fam} | {f(r.net)} | {f(r.cd, 3)} | {f(r.npd)} | {f(r.md_r, 0)} | {f(r.rew_r)} | {f(r.pnl_r)} | {f(r.net_r)} |")
