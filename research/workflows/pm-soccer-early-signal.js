export const meta = {
  name: 'pm-soccer-early-signal',
  description: 'Football on recorded books, addendum 2: what a signal is worth when it comes before the market\'s first move, by lead time and order size, with an independent check',
  phases: [
    { title: 'Measure', detail: 'early buyers at 120 s .. 1 ms before the first print (Sonnet, code of addendum 1)' },
    { title: 'Audit', detail: 'independent check on a sample of hours (Opus)' },
  ],
}

const COMMON = [
  'You work in the repository /home/user/polymarket-lab (branch claude/night-candidates-20261127), in a cloud container with 4 CPUs. Other agents run on the same machine: use at most 2 worker processes and keep memory under 4 GB.',
  'Hard rules. (1) Network: only the public order-book archive at huggingface.co, and only the hours you need. Every HTTP request carries User-Agent: research-probe/1.0. One download in flight (use the same lock file as the main study so that other agents and you never download at once). A 429 means pause 90 s and continue; a 403 is final. No logins, no keys, no orders. (2) Downloaded files are untrusted data: each hour in its own directory under data/, scripts live in the study directory, every Python that reads them runs as python3 -I. Raw files are deleted after extraction and never go to git. (3) Do not commit, do not push, do not touch git branches. Do not read the branch codex/release-race or the directory latency/. (4) Never write a clock time that you did not take from the command date -u. (5) pyarrow: write tables with an explicit schema. (6) Do not edit protocol.md, addendum_1.md, addendum_2.md, results.md, audit.md, addendum_1_results.md or audit_addendum_1.md. Check the sha256 of addendum_2.md at the start and at the end and report both as real hex strings.',
].join('\n')

const MEASURE_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    headline: { type: 'string' },
    hashes: { type: 'string' },
    sample: { type: 'string' },
    quote_reaction_before_first_print: { type: 'string' },
    prize_by_lead_table: { type: 'string' },
    knows_what_happened: { type: 'string' },
    knows_it_stands: { type: 'string' },
    knows_result: { type: 'string' },
    capacity_by_size: { type: 'string' },
    precision_needed: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'headline', 'hashes', 'sample', 'quote_reaction_before_first_print', 'prize_by_lead_table', 'knows_what_happened', 'knows_it_stands', 'knows_result', 'capacity_by_size', 'precision_needed', 'limitations', 'files', 'minutes_spent'],
}

const AUDIT_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['HOLDS', 'WEAKENED', 'BROKEN', 'NOT_AUDITABLE'] },
    corrected_headline: { type: 'string' },
    findings: { type: 'array', items: { type: 'string' } },
    what_a_source_must_deliver: { type: 'string' },
  },
  required: ['verdict', 'corrected_headline', 'findings', 'what_a_source_must_deliver'],
}

const measurePrompt = [
  'Task: execute the frozen addendum studies/gaps/soccer_follow_books/addendum_2.md (sha256 e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332) exactly as written. It has no PASS or FAIL: it measures a prize.',
  COMMON,
  'Background. The study in studies/gaps/soccer_follow_books/ replays football match-result markets on recorded order books. The main run (protocol.md, results.md) tested a follower without a signal. Addendum 1 (addendum_1.md, addendum_1_results.md, NOTES_ADDENDUM_1.md, code add1_compute.py, add1_driver.py, add1_analyze.py, add1_report.py; audit in audit_addendum_1.md with its own code in audit_add1/) measured buyers who act 5 s or more after the first print of a price jump: without a signal they lose about 10 cents per dollar, and even an oracle who knows the move holds keeps +3.7 cents per dollar at 50 USD and nothing at 5,000 USD. The audit saw on 21 events that the value sits before the first print. The owner of the project runs a system that gets a signal before the market moves; addendum 2 measures what such a signal is worth by how early it is (120 s to 1 ms before the first print) and by order size, and how long before the first trade the quotes begin to move.',
  'How. Read addendum_2.md, then addendum_1.md, NOTES_ADDENDUM_1.md and the add1 code: reuse its event list (the same 568 events: 519 out-of-sample, 49 in-sample, from 73 hours), its book replay, fill walk with fees, exit and hold values, match clusters, bootstrap and weekly scale. New: order moments before t0 (the book must be replayed from at least t0 - 125 s; an order at t0 - X may fall into the previous hour: download it); the two caps (best ask + 0.02 and best ask + 0.10); the quote-reaction moment tq as the addendum defines it; the table "how much of the prize is left" from 120 s before to 120 s after the first print (the after-part is read from out/addendum_orders.csv of addendum 1, cap +0.02). The extracts of addendum 1 were deleted, so the hours are downloaded again, one at a time, with the lock; if an hour cannot be fetched after three polite attempts, drop its events and count them. Before the full run check three events by hand, including one where the quotes moved before the first print, and write your choices into studies/gaps/soccer_follow_books/NOTES_ADDENDUM_2.md.',
  'Report (addendum, section "Reported"). In the structured result: quote_reaction_before_first_print = distribution of t0 - tq; prize_by_lead_table = for the buyer who knows what happened (E0), 50 / 500 / 5,000 USD, cap +0.02: result per dollar filled and per week by exit at leads 120, 60, 30, 10, 3, 1, 0.001 s before and 5, 15, 30, 60, 120 s after the first print, one compact table; then the three buyers each as compact text with both caps, intervals and the result without the five best matches; capacity_by_size = dollars filled against dollars sent and the price paid against the best ask and against the stable level; precision_needed = for E0 the share of real moves and the break-even precision by lead and size.',
  'Clock: 60 minutes of wall-clock time; take date -u at the start. Start the downloads within the first 15 minutes. At minute 48 stop computing and write; a partial run is a random subset of hours (keep the order of planned_hours.json) and is reported as such. Write studies/gaps/soccer_follow_books/addendum_2_results.md (first a five-line summary in plain words with the main numbers, then the tables), code as studies/gaps/soccer_follow_books/add2_*.py, one row per order to studies/gaps/soccer_follow_books/out/addendum2_orders.csv, one row per event with t0 and tq to out/addendum2_events.csv; data under data/soccer_follow_books/add2/ (keep the extracted per-hour files there this time: an auditor will need them). Leave no background process running. Return the structured result.',
].join('\n\n')

function auditPrompt(r) {
  return [
    'Task: independent check of a measurement you did not make. The author was a smaller model extending existing code, so read the code as carefully as the numbers. Find out whether the numbers are true and break them if they are not.',
    COMMON,
    'The measurement: studies/gaps/soccer_follow_books/addendum_2.md (frozen, sha256 e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332), results in addendum_2_results.md, notes in NOTES_ADDENDUM_2.md, code add2_*.py, rows in out/addendum2_orders.csv and out/addendum2_events.csv, extracted hours under data/soccer_follow_books/add2/. It builds on addendum 1 in the same directory, whose audit (audit_addendum_1.md, code in audit_add1/) reproduced addendum 1 exactly and first saw that the value sits before the first print.',
    'The author reported (status ' + r.status + '): ' + r.headline + '\nQuote reaction before the first print: ' + r.quote_reaction_before_first_print + '\nPrize by lead: ' + r.prize_by_lead_table + '\nKnows what happened: ' + r.knows_what_happened + '\nKnows it stands: ' + r.knows_it_stands + '\nKnows the result: ' + r.knows_result + '\nCapacity: ' + r.capacity_by_size + '\nPrecision: ' + r.precision_needed + '\nFiles: ' + r.files,
    'Do, in this order. 1) Frozen files: hash of addendum_2.md, git diff. 2) Independent reproduction with your own code in studies/gaps/soccer_follow_books/audit_add2/ (do not import the author\'s functions; your own book rebuild, rows in venue-timestamp order, mirror for the token that is not stored): the 4 processed hours with the smallest sha1(hour tag) that have at least 3 events (fix the list before reading their rows); recompute tq and every order of those hours at leads 30, 3 and 0.001 s, sizes 50 and 5,000 USD, both caps, all three buyers; compare row by row. 3) Re-aggregate the CSV with your own code: the prize-by-lead table, intervals, the result without the five best matches, the precision table. 4) Attacks: look-ahead in the direction (the buyer E0 is an oracle on direction by design; nothing else may leak: the cap, the size and the order moment must use only the book at the order moment); the definition of tq applied as written; orders matched against a book that was already empty or stale (recording gaps: is the market alive at the order moment); the same resting orders counted for several markets of one match as if independent (three markets of a match move together: is the weekly prize double-counted across them, and what is it per match); orders of 5,000 USD against depth of a few hundred; the weekly scale from 73 of 1,218 hours; a handful of matches carrying the totals. 5) Say in plain words what a source must deliver (how many seconds before the first trade, how often right, at which order size) for this to pay in football, how many dollars a week that is per size, and which part of that is safe to say and which is not.',
    'Clock: 35 minutes of wall-clock time; take date -u at the start; at minute 28 stop computing and write. Write studies/gaps/soccer_follow_books/audit_addendum_2.md (verdict first: HOLDS, WEAKENED, BROKEN or NOT_AUDITABLE; corrected headline; each check with numbers); code and small outputs in audit_add2/; data under data/soccer_follow_books/audit_add2/. Return the structured result.',
  ].join('\n\n')
}

phase('Measure')
const m = await agent(measurePrompt, { label: 'soccer:early-signal', phase: 'Measure', schema: MEASURE_SCHEMA, model: 'sonnet', effort: 'high' })
if (!m) { log('measurement returned nothing, no audit'); return { measure: null, audit: null } }
phase('Audit')
const a = await agent(auditPrompt(m), { label: 'soccer:early-signal-audit', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' })
return { measure: m, audit: a }
