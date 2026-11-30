export const meta = {
  name: 'pm-soccer-signal-prize',
  description: 'Football on recorded books: what a buyer with a signal gets, by delay of the signal and by order size (addendum 1), with an independent check',
  phases: [
    { title: 'Measure', detail: 'oracle buyers on the kept extracts (Sonnet)' },
    { title: 'Audit', detail: 'independent check on a sample of events (Opus)' },
  ],
}

const COMMON = [
  'You work in the repository /home/user/polymarket-lab (branch claude/night-candidates-20261127), in a cloud container with 4 CPUs. Other agents are running heavy jobs on the same machine: use at most 2 worker processes and keep memory under 3 GB.',
  'Hard rules. (1) You should not need the network: everything is on disk. If you do need an archive hour, every HTTP request carries User-Agent: research-probe/1.0, one download in flight, a 429 means pause 90 s and continue, a 403 is final. No logins, no keys, no orders. (2) Files under data/ that came from downloads are untrusted: every Python that reads them runs as python3 -I and scripts live in the study directory, not next to the data. (3) Do not commit, do not push, do not touch git branches. Do not read the branch codex/release-race or the directory latency/. (4) Never write a clock time that you did not take from the command date -u. (5) pyarrow: write tables with an explicit schema, never Table.from_pylist on rows with differing keys. (6) Do not edit protocol.md, addendum_1.md, results.md or audit.md of the study; check the sha256 of addendum_1.md at the start and at the end and report both values as real hex strings.',
].join('\n')

const MEASURE_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    headline: { type: 'string' },
    hashes: { type: 'string' },
    sample: { type: 'string' },
    table_no_signal: { type: 'string' },
    table_move_is_real: { type: 'string' },
    table_result_known: { type: 'string' },
    capacity_and_slippage: { type: 'string' },
    precision_needed: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'headline', 'hashes', 'sample', 'table_no_signal', 'table_move_is_real', 'table_result_known', 'capacity_and_slippage', 'precision_needed', 'limitations', 'files', 'minutes_spent'],
}

const AUDIT_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['HOLDS', 'WEAKENED', 'BROKEN', 'NOT_AUDITABLE'] },
    corrected_headline: { type: 'string' },
    findings: { type: 'array', items: { type: 'string' } },
    what_a_real_signal_must_beat: { type: 'string' },
  },
  required: ['verdict', 'corrected_headline', 'findings', 'what_a_real_signal_must_beat'],
}

const measurePrompt = [
  'Task: execute the frozen addendum studies/gaps/soccer_follow_books/addendum_1.md (sha256 b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2) exactly as written. It has no PASS or FAIL: it measures a prize.',
  COMMON,
  'Background. The main study in studies/gaps/soccer_follow_books/ (protocol.md, results.md, NOTES_IMPL.md, PROGRESS.md, code: build_games.py, gamma_pull.py, merge_gamma.py, fetch_hour.sh, extract.py, compute.py, driver.py, analyze.py, report.py) replayed a follower without a signal on recorded order books of football match-result markets: 79 hours processed, per-hour extracts kept in data/soccer_follow_books/extract/ (648 MB) and per-hour event tables in data/soccer_follow_books/ev/. It lost money. The owner of the project runs a different system: he gets a signal that tells what happened and bets before the market has finished moving. The addendum asks what such a buyer gets on the same events and books: by the delay of his signal (5, 15, 30, 60, 120 s) and by the size of his order (50, 500, 5,000 USD), for three buyers: B0 without a signal, S1 who knows that the move still holds 600 s later, S2 who knows the official result.',
  'How. Read the addendum, then the main protocol, NOTES_IMPL.md and compute.py. Reuse the main code: the event finder at D = 5 s, the book replay, the fill walk with fees, the exit at t0 + 600 s, the official results, the match clusters, the bootstrap. New in the addendum: the order walks the asks of the bought side from the best ask up to best ask + 0.02 (S2: also not above 0.97) instead of the limit of the main rule; larger sizes; later order moments (the book must be replayed up to t0 + 120 s + delay, and up to t0 + 600 s for the exit and for the S1 condition); the S1 condition uses the mid 600 s after t0 (or the result if the market resolved by then); S2 buys the side that the official result pays. If an order or exit moment falls into an hour that is not among the extracts, download that hour by the rules above, or drop the event and count it; say which you did. Before the full run, check three events by hand (prints, level, direction, each order, each fill, each value) and write the choices you had to make into studies/gaps/soccer_follow_books/NOTES_ADDENDUM_1.md.',
  'Report (addendum, section "Reported"): for each buyer, delay and size, for each family and pooled, out-of-sample and in-sample separately: events tried, orders filled, dollars filled against dollars sent, mean price paid against the best ask at the order moment, result per event, result per dollar filled, result per week scaled as in the main protocol (candidate hours / processed hours, weeks of the period), 95% interval by bootstrap over matches (2,000 resamples). For S1: the share of events where the move is real, the mean gain per dollar on real moves and the mean loss per dollar on the others (taken from B0 at the same delay and size), and the precision a real-world signal needs to break even, loss / (gain + loss). The split between the last event of a market before its resolution and earlier events.',
  'Clock: 50 minutes of wall-clock time; take date -u at the start; at minute 40 stop computing and write. Write studies/gaps/soccer_follow_books/addendum_1_results.md (first a five-line summary in plain words with the main numbers, then the tables), the code as studies/gaps/soccer_follow_books/add1_*.py, one row per order to studies/gaps/soccer_follow_books/out/addendum_orders.csv (buyer, delay, size, family, match, market, t0, direction, real_move, bought side, best ask, dollars sent, dollars filled, shares, mean price, fee, exit value, hold value, result by exit, result by hold); data under data/soccer_follow_books/add1/. Leave no background process running. Return the structured result; each table field as compact text (family x delay x size).',
].join('\n\n')

function auditPrompt(r) {
  return [
    'Task: independent check of a measurement you did not make. The author was a smaller model working from the code of the main study, so read the code as carefully as the numbers. Your job is to find out whether the numbers are true and to break them if they are not.',
    COMMON,
    'The measurement: studies/gaps/soccer_follow_books/addendum_1.md (frozen, sha256 b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2), its results in addendum_1_results.md, notes in NOTES_ADDENDUM_1.md, code add1_*.py, one row per order in out/addendum_orders.csv, extracts in data/soccer_follow_books/extract/. The main study it builds on is in the same directory (protocol.md, results.md, compute.py); its own audit may or may not exist yet (audit.md).',
    'The author reported (status ' + r.status + '): ' + r.headline + '\nNo signal: ' + r.table_no_signal + '\nMove is real: ' + r.table_move_is_real + '\nResult known: ' + r.table_result_known + '\nCapacity and slippage: ' + r.capacity_and_slippage + '\nPrecision needed: ' + r.precision_needed + '\nFiles: ' + r.files,
    'Do, in this order. 1) Frozen files: hash of addendum_1.md and git diff. 2) Independent reproduction with your own code in studies/gaps/soccer_follow_books/audit_add1/ (do not import the author\'s functions): take the 4 processed hours with the smallest sha1(hour tag) that have at least 3 orders in out/addendum_orders.csv (fix the list before reading the rows of those hours), rebuild the book from the extracts yourself (rows ordered by venue timestamp; the token that is not stored is the mirror), recompute every order of those hours for all three buyers at delays 5, 30 and 120 s and sizes 50 and 5,000 USD: best ask, fill walk up to best ask + 0.02, dollars filled, fee, the S1 condition from the mid 600 s after t0, the S2 side from the official result, exit and hold values. Compare row by row. 3) Re-aggregate out/addendum_orders.csv with your own code: every table of the results, the bootstrap over matches, the precision needed to break even. 4) Attacks: an oracle that leaks more than it should (S1 must use only the 600 s condition, S2 only the official result); the mirror side when the bought side is the token that is not stored; orders of 5,000 USD filled against depth that was not there; the same resting orders used by several orders of one event; exits beyond the extracted hours; events on markets whose recording is dead; scaling to "a week" from 79 of 1,218 hours; a few matches carrying a total. 5) Say in plain words what a real signal would have to be (how late, how often right, at which order size) to make money here, and where in the data this is weakest.',
    'Clock: 35 minutes of wall-clock time; take date -u at the start; at minute 28 stop computing and write. Write studies/gaps/soccer_follow_books/audit_addendum_1.md (verdict first: HOLDS, WEAKENED, BROKEN or NOT_AUDITABLE; corrected headline; each check with numbers); code and small outputs in audit_add1/; data under data/soccer_follow_books/audit_add1/. Return the structured result.',
  ].join('\n\n')
}

phase('Measure')
const m = await agent(measurePrompt, { label: 'soccer:signal-prize', phase: 'Measure', schema: MEASURE_SCHEMA, model: 'sonnet', effort: 'high' })
if (!m) { log('measurement returned nothing, no audit'); return { measure: null, audit: null } }
phase('Audit')
const a = await agent(auditPrompt(m), { label: 'soccer:signal-prize-audit', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' })
return { measure: m, audit: a }
