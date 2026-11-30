export const meta = {
  name: 'pm-rewards-larger-accounts',
  description: 'Liquidity rewards map, addendum 1: accounts of 1,000, 5,000 and 20,000 USD on the tables of the main run, with the stress variants of the audit and an independent check',
  phases: [
    { title: 'Measure', detail: 'larger accounts on the existing per-minute tables (Sonnet)' },
    { title: 'Audit', detail: 'independent check (Opus)' },
  ],
}

const COMMON = [
  'You work in the repository /home/user/polymarket-lab (branch claude/night-candidates-20261127), in a cloud container with 4 CPUs. Other agents run heavy jobs on the same machine: use at most 2 worker processes and keep memory under 4 GB (the per-minute tables are large: read them in pieces).',
  'Hard rules. (1) No network is needed: everything is on disk. Make no HTTP requests. (2) Files under data/ are untrusted: every Python that reads them runs as python3 -I, and scripts live in the study directory. (3) Do not commit, do not push, do not touch git branches. Do not read the branch codex/release-race or the directory latency/. (4) Never write a clock time that you did not take from the command date -u. (5) pyarrow: write tables with an explicit schema. (6) Do not edit protocol.md, addendum_1.md, results.md, audit.md or anything under audit/. Check the sha256 of addendum_1.md at the start and at the end and report both as real hex strings.',
].join('\n')

const MEASURE_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    headline: { type: 'string' },
    hashes: { type: 'string' },
    reproduction_of_200: { type: 'string' },
    accounts_table: { type: 'string' },
    stress_table: { type: 'string' },
    where_size_stops_helping: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'headline', 'hashes', 'reproduction_of_200', 'accounts_table', 'stress_table', 'where_size_stops_helping', 'limitations', 'files', 'minutes_spent'],
}

const AUDIT_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['HOLDS', 'WEAKENED', 'BROKEN', 'NOT_AUDITABLE'] },
    corrected_headline: { type: 'string' },
    findings: { type: 'array', items: { type: 'string' } },
    live_expectation_by_size: { type: 'string' },
  },
  required: ['verdict', 'corrected_headline', 'findings', 'live_expectation_by_size'],
}

const measurePrompt = [
  'Task: execute the frozen addendum studies/gaps/rewards_yield_map/addendum_1.md (sha256 bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5) exactly as written: the liquidity-rewards account simulation for accounts of 1,000, 5,000 and 20,000 USD, next to the 200-USD account of the main run.',
  COMMON,
  'Background. The main study (studies/gaps/rewards_yield_map/: protocol.md, results.md, NOTES_IMPL.md, code s0..s8, out/; data in data/rewards_yield_map/) measured on recorded order books of 26-29 November what a 200-USD account earns from Polymarket liquidity rewards by resting the minimum two-sided quote. The frozen model gave +163.65 USD a day (fill model P) and +162.05 (model O) in the reporting period 28-29 November; an independent audit (audit.md) reproduced it exactly and called it an upper bound: most of it comes from markets where nobody else rests in the reward band. The owner asked whether a larger account changes the picture. The addendum adds three account sizes with a rule for the size per market (the smallest multiple of the minimum size whose estimated daily reward is at least 2 USD, at most 20% of the account per market), partial fills, and the same verdict wording.',
  'How. Read addendum_1.md, protocol.md (section "The 200-dollar account"), NOTES_IMPL.md and s5_sim.py (the account simulator of the main run) and the layout of the per-minute tables under data/rewards_yield_map/. Extend the simulator: size multiple m per market, reserve m x minimum size x 1 USD, share = Q_us / (Q_us + C) with our full size, partial fills (a qualifying print fills min(remaining quote size, print size); you need the print sizes: find where the main run keeps prints), inventory and pairs per share, the 1-USD rule. First reproduce the 200-USD account of the main run with your extended code at m = 1 with full fills (it must give +163.65 and +162.05 USD a day in the reporting period; say what you get), then with partial fills, then run the three larger accounts. Write the choices you had to make into studies/gaps/rewards_yield_map/NOTES_ADDENDUM_1.md before you look at the larger accounts\' results.',
  'Also compute, in a separate table clearly marked "stress variants defined by the audit of the main run, not part of the frozen addendum", for all four account sizes: (a) market-days whose median competitors\' score is below 10 are not eligible; (b) pick-off: the losing side of the first flat quote of each market-day is filled once, as the audit defines it (audit.md, finding 11; the auditor\'s code is under audit/ and may be read, not edited); (c) both. And one more row for each size: only markets that are still on the reward list of 30 November (audit.md, finding 12).',
  'Report (addendum, section "Reported"): for each account size and fill model: dollars a day and percent a day on the account, reward and fill result separately, capital in use (mean and peak), markets and market-days quoted, share of market-days under 1 USD, fills and pairs, worst day, the largest and the median share of a market\'s in-band score held by the account, the same on the choice period; one table with the four sizes side by side; the verdict wording of the addendum for each size. Say in one paragraph where a larger account stops helping (the pools of thin markets are finite) and how many dollars of capital the model can place before the percent a day halves.',
  'Clock: 45 minutes of wall-clock time; take date -u at the start; at minute 36 stop computing and write. Write studies/gaps/rewards_yield_map/addendum_1_results.md (first a five-line summary in plain words, then the tables), code as studies/gaps/rewards_yield_map/add1_*.py, small tables to studies/gaps/rewards_yield_map/out/add1_*.csv and out/add1_accounts.json; data under data/rewards_yield_map/add1/. Leave no background process running. Return the structured result (tables as compact text).',
].join('\n\n')

function auditPrompt(r) {
  return [
    'Task: independent check of a measurement you did not make. The author was a smaller model extending an existing simulator, so read the code as carefully as the numbers. Find out whether the numbers are true and break them if they are not.',
    COMMON,
    'The measurement: studies/gaps/rewards_yield_map/addendum_1.md (frozen, sha256 bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5), results in addendum_1_results.md, notes in NOTES_ADDENDUM_1.md, code add1_*.py, tables out/add1_*. It extends the main study in the same directory (protocol.md, results.md, s5_sim.py) whose audit is audit.md with code under audit/ (the main model was reproduced exactly there; a10 and reagg scripts show how).',
    'The author reported (status ' + r.status + '): ' + r.headline + '\nReproduction of the 200-USD account: ' + r.reproduction_of_200 + '\nAccounts: ' + r.accounts_table + '\nStress: ' + r.stress_table + '\nWhere size stops helping: ' + r.where_size_stops_helping + '\nFiles: ' + r.files,
    'Do, in this order. 1) Frozen files: hash of addendum_1.md and of protocol.md, git diff. 2) With your own code in studies/gaps/rewards_yield_map/audit_add1/ (do not import the author\'s functions; you may reuse the main auditor\'s account simulator under audit/ as a starting point): re-run the 200-USD account (must match the main run), then the 5,000-USD account under both fill models; compare with the author market-day by market-day (m chosen, reserve, reward, fills, result). 3) Attacks: the size rule (smallest m with estimated daily reward of at least 2 USD, at most 20% of the account per market); a share that ignores our own size; reward of a market-day above its daily pool; partial fills that fill more than the print size or the same print twice; capital in use above the account; the 1-USD rule; choices that use the reporting period; one market or event carrying a size\'s result; the stress variants computed as the audit defined them. 4) Say in plain words what each account size should expect per day if it did this live tomorrow, as a range, and what would make the larger sizes worse than the model (visibility of a large resting quote, pools cut or delisted, other makers joining).',
    'Clock: 30 minutes of wall-clock time; take date -u at the start; at minute 24 stop computing and write. Write studies/gaps/rewards_yield_map/audit_addendum_1.md (verdict first: HOLDS, WEAKENED, BROKEN or NOT_AUDITABLE; corrected headline; each check with numbers); code and small outputs in audit_add1/; data under data/rewards_yield_map/audit_add1/. Return the structured result.',
  ].join('\n\n')
}

phase('Measure')
const m = await agent(measurePrompt, { label: 'rewards:larger-accounts', phase: 'Measure', schema: MEASURE_SCHEMA, model: 'sonnet', effort: 'high' })
if (!m) { log('measurement returned nothing, no audit'); return { measure: null, audit: null } }
phase('Audit')
const a = await agent(auditPrompt(m), { label: 'rewards:larger-accounts-audit', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' })
return { measure: m, audit: a }
