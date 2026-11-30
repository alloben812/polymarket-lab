# Audit: company numbers as a race (earnings EPS markets)

Auditor: independent agent, fresh context, 2026-11-30. Code in `audit/` (does not import the author's scripts).
Method: AGENTS.md "Правила исследования", `docs/audit-checklist.md`, protocol.md, results.md, analyze.py.

## Verdict: HOLDS (negative result stands; one headline number is overstated, which only strengthens the negative)

## 1. Independent recomputation (`audit/recompute.py`, raw cache only)
From `events_closed.json`, `tapes/*.json`, `edgar/*.json`: own parser, own filing window (acceptance time +-1 day instead of
filingDate), own winner/offer mapping, own fill loop (limit 0.97, 600 s, S = 50, fee 0.01 x q(1-q) per share, displacement allowed).
- Late part, 257 markets with T_edgar. EDGAR timing (acceptance + 28.9 + 2 s): 14 markets filled, sum net **$133.65** (author $134 / 14). Match.
- Late part, d = 5 s from T0 = min(T_edgar, T_react): 35 filled, sum net **$341.59** (author $341 / 35). Match.
No wrong sign, join, time zone or double-counted fee found in these two numbers.

## 2. Things checked and clean
- Anchor: of 97 late+early markets that were below 0.5 thirty minutes before T_edgar, 93 reach 0.90 within +-30 min of T_edgar; 2 later, 2 never.
  So the "first 8-K with Item 2.02" is the right filing in practice (`audit/anchor2.py`).
- Excluded 30 markets: mostly foreign filers (6-K), 8 US filers lost to the endDate window or ticker map (MKTX, DY, MKC, DASH, ROKU, TXRH, DKS, URBN).
  1.7% of the sample; cannot change the conclusion (`audit/excluded.py`).
- Fee rate does not decide anything (author's 0.04 sensitivity moves numbers 1-3%; confirmed by formula).
- Does a tape-only fill rule hide a big pool of unhit stale offers? L2 archive, late part, winner-token best ask at EDGAR + 31 s: <= 0.90 in only
  9 of 183 covered markets, <= 0.80 in 6, <= 0.50 in 3 (`audit/l2_resting.py`). Resting stale liquidity is rare, consistent with the tape result.

## 3. Doubtful parts (weakened, not broken)
1. **The d = 5 s headline (+$341) is not executable even in principle.** T_react is defined on the winner-equivalent price, so the trigger
   already knows the direction. Re-run with an outcome-blind trigger (first print moving the implied Yes price by >= 0.10 in either direction,
   follow the side that rose; same fills, fee and S = 50; `audit/follower.py`, one added diagnostic family, 3 delays): late d5 17 fills, **+$68 (CI -30..200)**,
   13 of 17 winners, worst -$16.8; d10 +$62; d30 +$54. Early part d5 +$121 in 8 fills. The "paper" pass of the protocol rule at d5 is therefore mostly look-ahead on direction.
2. **The 20-market rule is borderline for the only reachable timing.** EDGAR timing: late 14 markets / $134, early 7 / $273; pooled 21 markets / $407 over 121 days
   (about $3.4/day at S = 50, still an upper bound with displacement and perfect direction). The protocol said late part only, so the author applied it correctly; but "fails" rests on 14 vs 20.
3. **L = 28.9 s is the pivotal parameter and is thin**: n = 14 filings, one Monday outside the season, from a US sandbox, 3-10 s poll (floor 20 s).
   At L <= 5 s the author's own sens_L gives 25 late markets / $266 (about $4.4/day at S = 50). Faster channels were not measured: guessed accession URL for
   self-filers, company IR pages, free wire RSS from a Mac (BusinessWire/GlobeNewswire only blocked in the sandbox), paid SEC streams. Even if one works, the upper bound is a few dollars a day at 50 USD.
4. Incumbent claim (16-35 s) rests on the author's L2 matching; I did not redo it. The EDGAR-timing fills at +31..35 s sit inside that window, so they are contested.

## 4. Numbers for the owner
Upper bound, in season, perfect direction, displacing the real taker: about $1-2/day at S = 20-50 (account ~200 EUR) at the reachable timing; $6/day at S = 200.
Realistic (wrong parses cost a full stake, about $45, against ~$10 average win; non-GAAP direction is judgement): about zero. A 50-100 USD test needs months for ~0.2 reachable fills a day.

## 5. Not done
No new live latency measurement (sandbox cannot see the wire from Serbia). No re-run of the L2 incumbent matching. Family B not audited.
