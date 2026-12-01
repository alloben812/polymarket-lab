"""Auditor: CF6 monthly totals of the CF6 issued in the following month (header DDHHMM), own parse."""
import re
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/txt/"
HDR = re.compile(r"^(CXUS\d\d) (K\w{3}) (\d{6})", re.M)
for st in ("NYC", "SEA"):
    t = open(D + f"CF6{st}.txt", errors="replace").read(); ms = list(HDR.finditer(t))
    rows = []
    for i, m in enumerate(ms):
        b = t[m.start(): ms[i+1].start() if i+1 < len(ms) else len(t)]
        mo = re.search(r"MONTH:\s+(\w+)", b); tot = re.search(r"TOTAL FOR MONTH:\s+(\S+)", b); sm = re.search(r"^SM\s+(.*)$", b, re.M)
        rows.append((m.group(3), mo.group(1) if mo else None, tot.group(1) if tot else None))
    for mon in ("SEPTEMBER", "OCTOBER", "NOVEMBER"):
        r = [x for x in rows if x[1] == mon]
        # products issued on day 01/02 of next month (header day small) are the final ones
        fin = [x for x in r if int(x[0][:2]) <= 2]
        print(st, mon, "n", len(r), "final (issued day 1-2):", fin[:3])
