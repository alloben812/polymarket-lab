# Football match result, follow the jump: replay on recorded order books

**Result: {DEC}.**

Protocol: `protocol.md` (frozen, not edited). sha256 at the start of the work: `{SHA0}`; at the end: `{SHA1}` (frozen value `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`).
Clock (all from `date -u`): started 2026-11-30 {T0} UTC; the main run was started at 21:02 UTC (minute 13); stopped at {TSTOP} UTC (minute 70, hours in progress finished); finished {TEND} UTC.

Process: the first start of the main run (21:00:31 UTC) lost its first hour to the container's out-of-memory killer; extract.py was fixed and the run restarted at 21:02 (no definition changed, see NOTES_IMPL.md). No HTTP 429 and no failed hour in the final run. Files in this folder named `addendum_1.md`, `add1_*`, `NOTES_ADDENDUM_1.md` belong to another session's addendum and are not part of this run.

Question: does rule R1 (buy in the direction of a print jump, event decided only from prints received by t0 + D, order filled against the recorded book, exit at +600 s) make money after fees on football match-result markets of matches the tape sample did not contain?

**Hours: candidate / processed = {hc} / {hp}.** The hours were taken in sha1 order of the hour tag, so this is a random sample of the candidate hours, not the whole period (a partial run, reported as such). USD a week = total x {scale} (candidate hours / processed hours) / {weeks} weeks.

Sample (from the lab gamma listing and `sample_full.json.gz`): all 24,494 listed markets of the two families, 9,501 matches. In-sample (never part of the verdict): 254 matches, 762 markets. Out-of-sample: 9,247 matches, 23,732 markets (soccer-top-ml 564 matches / 1,692 markets; soccer-other-ml 8,683 matches / 22,040 markets), starts 2026-08-25 .. 2026-11-27. Candidate hours (at least 5 out-of-sample matches in play): 1,218. Matching delay from gamma: 1 s for all 24,494 markets; fee rate 0.05 (15 markets 0.03).
