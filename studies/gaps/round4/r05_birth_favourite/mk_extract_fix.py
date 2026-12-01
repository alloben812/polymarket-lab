"""R4-05 repair pass. The main pass (s2_extract.py) lost the archive hour 2026-11-29T19 (4 failed downloads; R4-04's code skips a hour whose download fails and goes on, which
leaves the replayed books stale after the hole). Entries whose exit lies at or after 29T19:00 come from triggers at or after 28T19:00, i.e. from markets created at or after
28T13:00. This script builds s2b_extract_fix.py = s2_extract.py with: separate state/output (hours_fix, state_fix.pkl), a candidate table restricted to nm_hour >= 28T12
(cands_fix.parquet), a retry of failed downloads (4 attempts, 60 s apart) and an abort when an hour still fails (no hole). Nothing else is changed."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
P = (_REPO + "/studies/gaps/round4/r05_birth_favourite")
s = open(f"{P}/s2_extract.py").read()
def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)
rep('HR = f"{OUT}/hours"', 'HR = f"{OUT}/hours_fix"')
rep('c = pq.read_table(f"{OUT}/cands.parquet", columns=["cid", "klass"]).to_pydict()', 'c = pq.read_table(f"{OUT}/cands_fix.parquet", columns=["cid", "klass"]).to_pydict()')
rep('stp = f"{OUT}/state.pkl"', 'stp = f"{OUT}/state_fix.pkl"')
rep('''            try:
                r = fetch_hour(h)
            except Exception as ex:
                r = None''', '''            r = None
            for att in range(4):
                try:
                    r = fetch_hour(h)
                except Exception as ex:
                    r = None
                if r is not None: break
                time.sleep(60)''')
rep('''            print("FETCH FAILED", tag, flush=True); slot.release(); continue''', '''            print("FETCH FAILED after retries", tag, "- abort, no hole", flush=True); os._exit(1)''')
open(f"{P}/s2b_extract_fix.py", "w").write(s)
