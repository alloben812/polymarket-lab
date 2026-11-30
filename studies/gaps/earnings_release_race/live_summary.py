"""Summarise the live feed-latency logs into out/live.txt (median Atom latency = L of the protocol)."""
import json, statistics as st
from pathlib import Path
D = Path("/home/user/polymarket-lab/data/gaps_earnings/live")
rs = [json.loads(l) for l in open(D / "feeds.jsonl")]
atom = [(r["seen"] - r["acc_ts"], r) for r in rs if r["src"] == "edgar_atom" and not r.get("baseline") and r.get("acc_ts")]
sub = [r for r in rs if r["src"] == "edgar_submissions" and "checked" in r]
prn = [r["seen"] - r["pub_ts"] for r in rs if r["src"] == "prn_rss" and not r.get("baseline") and r.get("pub_ts")]
lines = []
v = sorted(x for x, _ in atom)
lines.append(f"EDGAR Atom 8-K feed, first seen minus acceptance (poll 3-10 s): n={len(v)} values {[round(x,1) for x in v]}")
if v:
    lines.append(f"  median {st.median(v):.1f} s, min {v[0]:.1f}, max {v[-1]:.1f}")
first_sub = {}
for r in sub:
    first_sub.setdefault(r["acc"], []).append((round(r["checked"] - r["acc_ts"], 1), r["present"]))
lines.append(f"data.sec.gov submissions JSON checks (seconds after acceptance, present?): {first_sub}")
lines.append(f"PR Newswire earnings RSS, first seen minus pubDate (minute stamps, 30 s poll): n={len(prn)} {[round(x) for x in sorted(prn)]}")
dp = D / "dir_probe.jsonl"
if dp.exists():
    d = [json.loads(l) for l in open(dp)]
    lines.append(f"CIK directory index.json, folder visible minus acceptance (15 s poll): {[x['dir_minus_acc'] for x in d]}")
(Path(__file__).parent / "out" / "live.txt").write_text("\n".join(lines))
print("\n".join(lines))
