"""Render the numeric blocks of results.md from out/summary.json and out/losing.csv (prose is written by hand).
usage: python3 -I render.py <study_dir>  -> prints markdown to stdout"""
import sys, json, csv
S = sys.argv[1]
s = json.load(open(f"{S}/out/summary.json"))
vs, wa = s["verdict_sample"], s["whole_archive"]
vc, pc, cp = s["volume_conditions"], s["pass_conditions"], s["checkpoint_210"]
P = print
P(f"Decision: **{s['decision']}** ({s['reason']}).\n")
P("| # | condition | value | threshold | holds |\n|---|---|---|---|---|")
if cp:
    P(f"| 1 | checkpoint at the first 210 filled tickets: mean <= 0 stops (ARCHIVE-FAIL) | {cp['mean']} USD (ticket 210 at {cp['t_d']}) | <= 0 | {cp['fired']} |")
else:
    P("| 1 | checkpoint at the first 210 filled tickets | not reached | <= 0 | not reached |")
P(f"| 2 | volume: filled tickets | {vc['filled']} | >= 420 | {vc['filled'] >= 420} |")
P(f"| 3 | volume: events (clusters) | {vc['events']} | >= 100 | {vc['events'] >= 100} |")
P(f"| 4 | volume: calendar days from 2026-08-18 | {vc['calendar_days']} | >= 42 | {vc['calendar_days'] >= 42} |")
P(f"| 5 | pass: mean result a ticket | {pc['mean']} USD | >= 0.344 | {pc['mean_ok']} |")
P(f"| 6 | pass: lower 90% bound (ratio_cluster, cluster = event) | {pc['lower90']} USD | > 0 | {pc['lower90_ok']} |")
pa = s["pause_rule_60_days"]
P(f"| 7 | pause rule (not a verdict): fewer than 150 tickets in the first 60 days | {pa['tickets_first_60_days']} | < 150 pauses | {pa['fired']} |")
P(f"| 8 | replay gate: match of replayed best prices at decision moments | {s['replay_match_rate']} ({s['replay_checked']} decisions) | >= 0.97 | {s['replay_gate_pass']} |")
P("")
for nm, x in (("Verdict sample", vs), ("All processed filled tickets", wa)):
    P(f"**{nm}:** {x['n']} filled tickets, {x['clusters']} events, {x['cal_days']} calendar days ({x['ticket_days']} days with "
      f"tickets); losing {x['losing']}; total {x['total']} USD; mean {x['mean']} USD a ticket, se {x['se']}, lower 90% "
      f"{x['lower90']}, t {x['t']}; No won in {x['win_share']}; mean entry {x['mean_entry']} vs mean best ask at the trigger "
      f"{x['mean_trigger']}.\n")
