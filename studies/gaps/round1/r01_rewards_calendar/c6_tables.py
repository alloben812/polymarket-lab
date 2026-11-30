"""Prints the markdown tables of results.md from out/*.csv and out/all_results.json (so numbers are copied, not retyped)."""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import json, pandas as pd
O = HERE + "/out"
def pct(x): return "n/a" if pd.isna(x) else f"{100*abs(x) if abs(x)<1e-12 else 100*x:.2f}%"
def f2(x): return "n/a" if pd.isna(x) else f"{x:.2f}"
W = pd.read_csv(O + "/widths_28_29.csv")
print("| widths (sym / start) | D1 P | D1 O | D2 P | D2 O | D3 P | D3 O | gated no stress P | gated no stress O | raw reward in windows USD/day | fill loss avoided USD/day | D2 universe |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for _, r in W.iterrows():
    print(f"| {r.widths}{' (chosen)' if r.chosen else ''} | {pct(r.D1_P)} | {pct(r.D1_O)} | {pct(r.D2_P)} | {pct(r.D2_O)} | {f2(r.D3_P)} | {f2(r.D3_O)} | {f2(r.gated_nostress_P)} | {f2(r.gated_nostress_O)} | {f2(r.reward_in_windows_per_day_P)} | {f2(abs(r.fill_loss_avoided_per_day_P))} | {pct(r.D2_universe_P)} |")
print()
C = pd.read_csv(O + "/choice_26_27.csv"); print(C.round(3).to_markdown(index=False) if hasattr(C, "to_markdown") else C.round(3).to_string(index=False))
