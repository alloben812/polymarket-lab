# RND2-02 audit

Auditor: independent session, 2026-12-01 00:27 to 00:32 UTC (`date -u`). Own code: `audit/audit.py`, output `audit/audit_numbers.json`.
Nothing from the executor's scripts was imported. Inputs were the executor's downloaded files in `data/r02_annual_lists/`. Nothing was downloaded again.

## Verdict: HOLDS

The reported verdict, INCONCLUSIVE, follows from the frozen rules and the data.
- Under the round2/COMMON.md order, the frozen reading is INCONCLUSIVE for two reasons. The Spotify headline was pre-priced, so by D3 its numbers are uncomputable. The TIME headline tape is flagged truncated by the frozen D3 proxy.
- If the proxy flag is lifted, the verdict is still INCONCLUSIVE (Spotify).
- If both flags are ignored, no kill fires (K1 or K2 holds in 1 of 3 publications, 2 are needed) and the pass fails (Google cell 0.00), so the verdict is INCONCLUSIVE (neither).
- No reading I could build gives KILL or CANDIDATE. That includes the protocol's narrower Google event list and dropping the TIME release-day event.

## Frozen files

| file | sha256 now | at cb84c0d | git diff cb84c0d |
|---|---|---|---|
| round2/COMMON.md | 127c04a62d3a0261... | same | empty |
| round1/COMMON.md | 1751e69326f56dde... | same | empty |
| round2/r02_annual_lists/protocol.md | 88770b391116fa62... | same | empty |

`NOTES_IMPL.frozen.md` hashes to 14508578...f40, which matches results.md. It is not in git, so the only proof that it came before the data is file times:
- the frozen copy is dated 00:21:08;
- the first tape is dated 00:21:43;
- `events_legs.json` is dated 00:20:31.

## What I recomputed (all of it, no sampling)

| item | executor | audit | match |
|---|---|---|---|
| C per publication (min closedTime over all legs of the headline, from raw gamma event objects) | G 12-04 07:25:53, S 12-03 16:39:31, T 12-11 16:17:49 | same | yes |
| winners (gamma outcomePrices, one Yes=1 per ladder) | 21 winner legs | same, no mismatch | yes |
| A | G 2025-12-04 03:17:33; S 12-01 16:41:56; T 12-10 22:04:12 | same | yes |
| Spotify pre-priced | last print before S 0.982 | 0.982; all 928 pre-S prints are 0.973 or higher | yes |
| headline completeness proxy | G yes, S yes, T no | same; T oldest row 12-10 21:13:02, leg start 06-26 | yes |
| T headline shares vs gamma volume | 3,992,555.05 / 3,992,555 | same (ratio 1.0000000) | yes |
| usable side events | 7 / 6 / 3 | 7 / 6 / 3 | yes |
| median lag s | 206 / 2,655 / -82,900 | 206 / 2,655 / -82,900 | yes |
| median abs lag s | 324 / 2,655 / 82,900 | same | yes |
| pool [A+5, A+35] at 0.95, USD | 0.00 / 0.00 / 34.80 | 0 / 0 / 34.80 | yes |
| 50 USD cell | 0.00 / 0.00 / 34.80 | same | yes |
| winners >= 0.95 before A | 0 of 7 / 5 of 6 / 1 of 3 | same | yes |
| K1, K2, Pass | as reported | same | yes |
| pool after A+35 s to C+6 h | 9,104.17 / 33,722.05 / 287,943.66 | 9,104.18 / 33,722.05 / 287,943.67 | yes (rounding) |
| halves (8 + 8) | 1,851 s, 0.00; 157 s, 34.80 | same | yes |
| top 1/3/10 share | 100% each | same | yes |
| per-event lags and p_pre (18 rows of side_events) | table in results.md | same to the second and to 0.01 | yes |

The numbers in results.md agree with `out/publications.csv` and with my own numbers.

## Findings

1. **Pre-priced counted as "uncomputable" (the executor's rule, not the protocol's).** Size: decides which INCONCLUSIVE reason applies, not the verdict.
   - The protocol defines A as the first block ever at 0.90 or more. "Pre-priced, so not computable" is the executor's D3, frozen before any trade row was read and disclosed.
   - Under that rule Spotify's K2 hit (5 of 6) becomes non-binding.
   - Counted anyway, it gives 1 kill publication of 3, not 2.
   - The literal "first block ever" anchor for Spotify lies before the fetched tape, which was walked only to S - 1 h, so it cannot be checked from these files.
2. **The TIME truncation flag is a false positive of the frozen proxy.** Size: no effect on the verdict.
   - The walk was exhausted, and row sizes equal gamma volume to 0.05 shares.
   - Lifting the flag still leaves Spotify uncomputable.
3. **Google side list is wider than the specification.** Size: none on the verdict.
   - The specification names #1/#2 person, US, passings, series and movies. The executor added actor, athlete, song, news and game.
   - Restricted to the spec's categories found in gamma (#2 person, passings, movie; TV show has no tape), Google has 3 usable events: median lag 108 s, median absolute lag 324 s, pool 0.00, p_pre 0.17 / 0.94 / 0.78. K1 no, K2 no, pass no.
4. **The TIME side sample is fragile.** Without the release-day ladder, TIME has 2 usable side events, which is below the sample condition and gives INCONCLUSIVE all the same.
5. **One event carries the pool.** The whole 34.80 USD pool is one event (TIME "human", winner-BUY rows at 0.87). The executor reported this.
6. **No look-ahead found in the decision clock.**
   - A, the lags and p_pre use only rows up to their own timestamps.
   - The winner comes from gamma by construction. The protocol allows this as a ceiling, and results.md says so in its first paragraph.
   - C is a closedTime, which is a hindsight window boundary. It only bounds the search window and is disclosed.
   - Ties at the last pre-A second (3 Google events) give the same or a below-0.95 p_pre either way.
   - The TIME "woman" p_pre of 0.25 is real data: "Yes" traded at 0.6 to 0.8 between 21:44 and 22:02 UTC on 2025-12-10.
7. **Requests broke the 2 s per host rule on gamma (disclosed).**
   - `find_events.py` sleeps 2 s only after a non-empty page. After an empty page or an error, the next request follows at the helper's 0.04 s spacing.
   - About 150 gamma metadata requests went this way. No 429 or 403 was seen.
   - The tag_slug queries (8 returned 406) and the event lookups are not in any saved script, so that part of the request trail cannot be reproduced.
   - data-api: 35 requests at 2.05 s spacing in code with UA `research-probe/1.0`. `fetch.log` agrees.
8. **"Scripts edited only to replace absolute paths" is not exact for `find_events.py`.** The diff against commit edc5c23 (00:12:58, before the search ran) also changes logic: results accumulate into `search_union.json`, and a date filter is applied to the print. This affects event discovery only, and the event list was fixed before trades were read. No effect on any number.

## What is safe to say

- RND2-02 is INCONCLUSIVE, and the verdict is robust to every reading tried.
- On Google, side winners first printed at 0.90 or more between 42 and 370 s after the headline did (median 206 s), with no leak. But the [A+5, A+35] window holds no buyable print at 0.95 or less, so the 50 USD cell is 0 in every publication except TIME (34.80 USD from one event).
- Spotify winners were priced at 0.97 to 0.99 days before the release.

## What is not safe to say

- That the family is killed. Neither kill condition fires in 2 of 3 publications in any reading.
- That a later window "has" 9,104 USD or 287,944 USD. Those are tape rows after A+35 s, not fills, and no rule tested them.
- Anything about a blind rule. The rule buys the leg that later won.
- Anything general from three publications and 16 side events.
