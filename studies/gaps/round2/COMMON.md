# Round 2 tests: rules common to the five protocols

Written by the coordinator session on 2026-12-01 00:10 UTC, before any number of these tests was computed. Each `protocol.md` in
the subfolders is frozen from the commit that carries it: no changed thresholds, no added variants, no changed decision
rule. Ideas that come up later go to a section "Ideas, not tested" of the test's results.md.

Everything in `studies/gaps/round1/COMMON.md` applies to round 2 as well (verdicts, data rules, files, reporting),
with the changes below. Where the two files differ, this file decides for round 2.

## Where the hypotheses come from

Round 2 of synthesis (run wf_03e9d6c1-383): `docs/strategy-pool.md`, section «Раунд 2», and `catalog/pool.json`, ids
RND2-01..RND2-05. Each protocol carries the critic's specification word for word (in Russian) and the coordinator's
clarifications. Where the two differ, the clarifications decide.

## Verdict order

A sample condition that is not met, or a deciding number that cannot be computed, gives INCONCLUSIVE and ranks above
every kill condition. A kill condition is applied only to deciding numbers that could be computed on a sample that
meets the sample condition.

## Requests to other machines (stricter than round 1)

- Before the first request to a host: read its robots.txt and, where the site has them, its terms of use. If either
  forbids automated reading, or the terms could not be read, the host is not used and this is reported.
- A 403 on any path of a host, robots.txt included, is final for the whole host.
- Never requested: ESPN, LiveScore, 365Scores, BBC, SofaScore, FotMob, Flashscore; `data.giss.nasa.gov` and
  `api.weather.gov` (their robots.txt forbid programs); `bls.gov` and `api.bls.gov`.
- Allowed without a further check: Polymarket's public read-only interfaces (gamma, the data API, the CLOB market-data
  endpoints, the public perps client documented in `data/pm_docs/`), the USGS earthquake feeds and FDSN service, the
  Iowa Environmental Mesonet archive already used by the lab, and the recorded-book archive on Hugging Face.
- Neutral User-Agent `research-probe/1.0`, at most one request per 2 s per host, one archive download in flight per
  agent, a 429 means pause 90 s. No logins, no keys, no trial accounts, no paid data, no video or audio.
- Machine: one process per agent, at most 2.5 GB of RAM, at most 1.5 GB of new files under `data/<test folder name>/`;
  every downloaded archive hour is deleted right after extraction; files of other studies are never deleted.
