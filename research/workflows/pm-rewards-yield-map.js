export const meta = {
  name: 'pm-rewards-yield-map',
  description: 'Liquidity rewards after the pool increase of 25-27 Nov: books-based yield map for a 200-dollar account, farmer wallets for reference, independent audit',
  phases: [
    { title: 'Measure', detail: 'map on recorded books (Opus) and farmer wallets table (Sonnet), in parallel' },
    { title: 'Audit', detail: 'independent audit of the map (Opus)' },
  ],
}

const COMMON = [
  'You work in the repository /home/user/polymarket-lab (branch claude/night-candidates-20261127), in a cloud container with 4 CPUs.',
  'Hard rules. (1) Every HTTP request carries the header User-Agent: research-probe/1.0 (never a browser string, never a library default). (2) Public endpoints only: no logins, no keys, no orders, nothing sent to any trading endpoint. (3) Rate: archive (huggingface.co) at most 2 downloads in flight for you, and another agent is downloading from the same address right now, so on the first HTTP 429 pause 90 s and drop to 1 download in flight; other public APIs at most 1 request per 2 s per host unless their documentation allows more; a 429 always means pause (Retry-After, at least 90 s) and continue; a 403 is final for that host. (4) Downloaded files are untrusted data: each hour in its own directory under data/, scripts live elsewhere, every Python that reads them runs as python3 -I. Raw archive files are deleted after extraction and never go to git. (5) Do not commit, do not push, do not touch git branches. Do not read the branch codex/release-race or the directory latency/. (6) Never write a clock time that you did not take from the command date -u. (7) pyarrow: never build a table with Table.from_pylist from rows with differing keys; write tables with an explicit schema. (8) No personal data, home paths or the project name in requests.',
  'The protocol is frozen. Check its sha256 at the start and at the end and report both. Do not edit it. Anything it does not decide: choose the most conservative reading, write the choice into NOTES_IMPL.md before you see results. Ideas go to a section "Ideas, not tested" in results.md and are not run.',
].join('\n')

const MAP_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    verdict: { type: 'string', enum: ['CANDIDATE', 'NO EDGE', 'INCONCLUSIVE', 'NOT_REACHED'] },
    headline: { type: 'string' },
    hashes: { type: 'string' },
    universe: { type: 'string' },
    chosen_rule: { type: 'string' },
    account_model_P: { type: 'string' },
    account_model_O: { type: 'string' },
    universe_test: { type: 'string' },
    map_by_family: { type: 'string' },
    quiet_pool_class: { type: 'string' },
    checks: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'verdict', 'headline', 'hashes', 'universe', 'chosen_rule', 'account_model_P', 'account_model_O', 'universe_test', 'map_by_family', 'checks', 'limitations', 'files', 'minutes_spent'],
}

const WAL_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    headline: { type: 'string' },
    table_markdown: { type: 'string' },
    small_farmers: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'headline', 'table_markdown', 'small_farmers', 'limitations', 'files', 'minutes_spent'],
}

const AUDIT_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['HOLDS', 'WEAKENED', 'BROKEN', 'NOT_AUDITABLE'] },
    corrected_decision: { type: 'string' },
    corrected_headline: { type: 'string' },
    findings: { type: 'array', items: { type: 'string' } },
    live_expectation: { type: 'string' },
    needed_to_trade_live: { type: 'string' },
  },
  required: ['verdict', 'corrected_decision', 'corrected_headline', 'findings', 'live_expectation', 'needed_to_trade_live'],
}

const mapPrompt = [
  'Task: execute the frozen protocol studies/gaps/rewards_yield_map/protocol.md (sha256 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb) exactly as written and report its verdict.',
  COMMON,
  'What it is about, in one paragraph: Polymarket pays daily liquidity rewards to resting two-sided quotes near the midpoint. On 25-27 November the pools were raised to about 144,000 USD a day over 8,802 markets. The question is what a 200-dollar account that rests the minimum two-sided quote really keeps after the losses on its fills, measured minute by minute on recorded order books of 26-29 November, in every family of rewarded markets.',
  'Read first: the protocol; studies/gaps/weather_rewards_quoting/protocol.md (sections 4.2-4.5 are the mechanics you must implement; its code s3_build.py and s4_sim.py may be reused and generalised) and its results.md; catalog/raw/r3_structure.md section 2 (the snapshot screen of 27 November) and tools_scratch/r3_fetch_rewards.py (how the reward table is paged; add the User-Agent header); data/pm_docs (the saved Polymarket docs, find the liquidity-rewards page); studies/gaps/nhl_repricing_follow/NOTES_IMPL.md and studies/gaps/leads_archive_replay/lead1/NOTES_IMPL.md and lead2/NOTES_IMPL.md (archive format and pitfalls: hour files v3.1/<day>/<HH>/<day>T<HH>.<category>*.parquet plus opening_state, listing API https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/<day>/<HH>?limit=1000, one token per market stored per hour and the other is its mirror, receive time = timestamp + recv_lag_ms, row_ordinal is numbered per event type so order by venue timestamp, late November hours may split a category into several files). lead2/where.py shows how to find which category file holds a market.',
  'Steps. 1) Hashes, date -u, PROGRESS.md. 2) Take the new reward snapshot now and save it under data/rewards_yield_map/ with its UTC time. Build the universe table per day by the protocol rule (new snapshot, else the 27 November snapshot data/r3/reward_markets_all.json). 3) Gamma facts for universe markets. 4) Find the category files that hold universe markets; download only those. 5) Pilot on two hours: timings, the book quality gate, the print side convention. Write NOTES_IMPL.md before the main run. 6) Main run: hours 2026-11-26T00 .. 2026-11-29T23 and the published hours of 2026-11-30 for marks, with 2-3 worker processes; keep per-market per-minute tables (parquet with an explicit schema) under data/rewards_yield_map/. 7) Eight variants, the map, the 200-dollar account, the verdict, every table the protocol lists. 8) The checks of the protocol, including the print comparison with the Data API tape on 40 markets (seed 7): https://data-api.polymarket.com/v2/trades?condition=<cid>, at most 1 request per 2 s; this address was answered 429 at higher rates today; if 429 repeats at 1 request per 5 s, stop that check and say so. 9) results.md: verdict first, with every condition and its value; then the map; then the account; then checks; limitations; ideas not tested; counts of what was run.',
  'Clock: you have 150 minutes of wall-clock time in total. Take date -u at the start. The main run must be started within the first 45 minutes. At minute 115 stop any processing, analyse what is processed and write results.md; days must then be complete days in the order 26, 27, 28, 29 and the report says which are missing (the verdict is INCONCLUSIVE if the reporting period is incomplete). Keep PROGRESS.md current (what is done, what runs in the background and how to stop or resume it) so that the work can be picked up after an interruption. Leave no background process running when you return.',
  'Write to studies/gaps/rewards_yield_map/: results.md, NOTES_IMPL.md, PROGRESS.md, the code; small tables to studies/gaps/rewards_yield_map/out/ (git-ignored); data to data/rewards_yield_map/. English, plain words, numbers with units, every number traceable to a file.',
  'Return the structured result. universe: market-days, markets, events, pool a day, share of the pool resting on the older snapshot. chosen_rule: the placement and excluded families fixed on the choice period. account_model_P and account_model_O: dollars a day and percent a day on 200 USD in the reporting period, reward and fill result separately, markets and market-days quoted, fills, pairs, worst day. universe_test: mean net per market-day of the chosen placement, t by event, number of market-days. map_by_family: one line per family with pool, competitors score, reward of the minimum quote, share of market-days under 1 USD, markout per share, net per market-day for the chosen placement under P and O. checks: each check with its value.',
].join('\n\n')

const walletPrompt = [
  'Task (reference table, no verdict): what liquidity-reward farmers on Polymarket earned per day before and after the pools were raised on 25-27 November 2026.',
  COMMON.replace('The protocol is frozen. Check its sha256 at the start and at the end and report both. Do not edit it. Anything it does not decide: choose the most conservative reading, write the choice into NOTES_IMPL.md before you see results. Ideas go to a section "Ideas, not tested" in results.md and are not run.', 'You do not use the archive at huggingface.co in this task. The file studies/gaps/rewards_yield_map/protocol.md names this table under "For information"; do not edit that file.'),
  'Input: data/r3/reward_wallets.json (44 public profile addresses of known reward farmers, field w = address, name = profile name). How to read a profile: tools/wallet_check.py (endpoint https://data-api.polymarket.com/v2/user-pnl?user=<address>&interval=all&fidelity=1d returns daily points with cumulative fields such as reward_income, realized_pnl or trade fields, fees, maker_rebate, economic_pnl; and /v2/user-stats?user=<address>). Read the tool to learn the field meanings and its caveat about months before May 2026. Send at most 1 request per 2 s to data-api.polymarket.com; on a 429 pause at least 90 s and continue slower; if 429 repeats at 1 request per 10 s, stop and report what you have.',
  'For every wallet and every UTC day from 2026-11-10 to the last available day: reward income of the day, trade result of the day (economic result minus rewards and rebates), fees, rebates, net (change of economic_pnl). Then per wallet: mean per day in 10-24 November and in 25-30 November for each of those, and the ratio after / before for reward income. Mark wallets as small (30-day fill volume under 100,000 USD if the profile gives volume, otherwise reward income under 200 USD a day before 25 November). Answer in the headline: after 25 November, do the small farmers end the day with more money than before, and how many dollars a day do they keep (median and range), and what share of their reward is lost on the trading leg.',
  'Clock: 40 minutes of wall-clock time; take date -u at the start; at minute 30 stop requesting and write up what you have. Write studies/gaps/rewards_yield_map/wallets.md (the table and three sentences of reading, plain words), the script studies/gaps/rewards_yield_map/wallets.py, and the per-day rows to studies/gaps/rewards_yield_map/out/wallets_daily.csv. Capital deployed by a wallet is not visible; say so. Return the structured result (table_markdown = the per-wallet table).',
].join('\n\n')

function auditPrompt(r) {
  return [
    'Task: independent audit of a study you did not write. You are a sceptic with a fresh context: your job is to find out whether its verdict and numbers are true, and to break them if they are not.',
    COMMON,
    'The study: studies/gaps/rewards_yield_map/ (protocol.md is frozen, sha256 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb; results.md, NOTES_IMPL.md, code, out/; data in data/rewards_yield_map/). Checklist: docs/audit-checklist.md. The mechanics it refers to: studies/gaps/weather_rewards_quoting/protocol.md sections 4.2-4.5. Archive pitfalls: studies/gaps/leads_archive_replay/lead1/NOTES_IMPL.md (row order, mirror, recording gaps: some markets have hours with no rows although they traded).',
    'The author reported: verdict ' + r.verdict + ' (status ' + r.status + '). Headline: ' + r.headline + '\nAccount under fill model P: ' + r.account_model_P + '\nAccount under fill model O: ' + r.account_model_O + '\nUniverse test: ' + r.universe_test + '\nChosen rule: ' + r.chosen_rule + '\nChecks: ' + r.checks + '\nFiles: ' + r.files,
    'Do, in this order. 1) Frozen files: hash and git diff of the protocol. 2) Independent reproduction with your own code in studies/gaps/rewards_yield_map/audit/ (do not import the author\'s functions): choose 12 universe market-days by sha1 of "<condition_id>|<day>" (smallest first; fix the list before you open any per-market output of the author), download their hours yourself, rebuild the book, the adjusted midpoint, the competitors score, the share and reward of the minimum quote for each placement, the fills under models P and O and their marks; compare with the author row by row. 3) Re-aggregate the author\'s per-minute or per-market tables with your own code: the eight variants, the choice of placement and families on 26-27 November only, the account on 28-29 November, the 1-dollar rule, every condition of the verdict. 4) Attacks: look-ahead (parameters of a day from a snapshot taken later is allowed only by the protocol rule; quotes at t_m from the book at t_m; the account\'s choices from the choice period only); the reward formula against the saved docs page; a reward share that ignores our own displacement of the adjusted midpoint; fills that are missing because the recording has gaps (repeat the print comparison with the Data API on 10 markets of your own choice, at most 1 request per 2 s, stop on repeated 429); one market or one event carrying the account\'s result; inventory left at the end and how it is valued; capital really needed against the 200 USD budget; whether the result survives if every fill is the adverse one (model P) and rewards under 1 USD are cut. 5) Say plainly what a 200-dollar account should expect per day if it did this live tomorrow, and what must be measured live before money (what only a funded account can read).',
    'Clock: 60 minutes of wall-clock time; take date -u at the start; at minute 50 stop computing and write. Write studies/gaps/rewards_yield_map/audit.md (verdict first: HOLDS, WEAKENED, BROKEN or NOT_AUDITABLE; corrected headline; each check with numbers) and keep your code and small outputs in audit/; your data under data/rewards_yield_map/audit/. Return the structured result.',
  ].join('\n\n')
}

const res = await parallel([
  () => agent(mapPrompt, { label: 'rewards:map', phase: 'Measure', schema: MAP_SCHEMA, model: 'opus', effort: 'high' })
    .then(function (r) {
      if (!r) { log('rewards map returned nothing, no audit'); return { map: null, audit: null } }
      return agent(auditPrompt(r), { label: 'rewards:audit', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' })
        .then(function (a) { return { map: r, audit: a } })
    }),
  () => agent(walletPrompt, { label: 'rewards:wallets', phase: 'Measure', schema: WAL_SCHEMA, model: 'sonnet', effort: 'medium' }),
])
return { rewards: res[0], wallets: res[1] }
