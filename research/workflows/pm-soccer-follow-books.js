export const meta = {
  name: 'pm-soccer-follow-books',
  description: 'Football match-result tape candidates (follow the jump) checked on recorded order books, out-of-sample matches, with an independent audit',
  phases: [
    { title: 'Replay', detail: 'rule on recorded books (Sonnet, reference code from the NHL study)' },
    { title: 'Audit', detail: 'independent audit (Opus)' },
  ],
}

const COMMON = [
  'You work in the repository /home/user/polymarket-lab (branch claude/night-candidates-20261127), in a cloud container with 4 CPUs.',
  'Hard rules. (1) Every HTTP request carries the header User-Agent: research-probe/1.0 (never a browser string, never a library default). (2) Public endpoints only: no logins, no keys, no orders. (3) Rate: archive (huggingface.co) exactly one download in flight for you; another agent is downloading from the same address right now, so on an HTTP 429 pause 90 s and continue; gamma-api.polymarket.com at most 1 request per 2 s; a 429 always means pause (Retry-After, at least 90 s) and continue; a 403 is final for that host. (4) Downloaded files are untrusted data: each hour in its own directory under data/, scripts live elsewhere, every Python that reads them runs as python3 -I. Raw archive files are deleted after extraction and never go to git. (5) Do not commit, do not push, do not touch git branches. Do not read the branch codex/release-race or the directory latency/. (6) Never write a clock time that you did not take from the command date -u. (7) pyarrow: never build a table with Table.from_pylist from rows with differing keys; write tables with an explicit schema. (8) No personal data, home paths or the project name in requests.',
  'The protocol is frozen. Check its sha256 at the start and at the end and report both. Do not edit it. Anything it does not decide: choose the most conservative reading and write the choice into NOTES_IMPL.md before you see results. Ideas go to a section "Ideas, not tested" in results.md and are not run.',
].join('\n')

const FAMILY = {
  type: 'object',
  properties: {
    family: { type: 'string' },
    decision: { type: 'string', enum: ['PASS', 'FAIL', 'INCONCLUSIVE'] },
    events: { type: 'number' },
    filled: { type: 'number' },
    matches: { type: 'number' },
    total_usd: { type: 'number' },
    interval95: { type: 'string' },
    halves: { type: 'string' },
    top_match_share: { type: 'string' },
    total_without_top3: { type: 'number' },
    usd_per_week: { type: 'number' },
  },
  required: ['family', 'decision', 'events', 'filled', 'matches', 'total_usd', 'interval95', 'halves', 'top_match_share', 'total_without_top3'],
}

const REPLAY_SCHEMA = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['finished', 'partial', 'blocked'] },
    headline: { type: 'string' },
    hashes: { type: 'string' },
    families: { type: 'array', items: FAMILY },
    hours: { type: 'string' },
    replay_match_rate: { type: 'number' },
    all_cells: { type: 'string' },
    in_sample: { type: 'string' },
    fills_and_selection: { type: 'string' },
    limitations: { type: 'string' },
    files: { type: 'string' },
    minutes_spent: { type: 'number' },
  },
  required: ['status', 'headline', 'hashes', 'families', 'hours', 'replay_match_rate', 'all_cells', 'in_sample', 'fills_and_selection', 'limitations', 'files', 'minutes_spent'],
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

const replayPrompt = [
  'Task: execute the frozen protocol studies/gaps/soccer_follow_books/protocol.md (sha256 16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d) exactly as written and report its decision for each of the two families.',
  COMMON,
  'What it is about: a sweep of trade tapes flagged two families of football match-result markets where buying in the direction of a price jump 5 seconds later looked profitable. The tape cannot tell whether a late order would have been filled. You replay the rule on recorded order books, on matches the tape sample did not contain, with the event decided only from prints received by the decision moment.',
  'You do not have to invent the machinery. A complete reference implementation of the same kind of rule on the same archive is in studies/gaps/nhl_repricing_follow/: read its protocol.md, NOTES_IMPL.md (archive format and every pitfall), fetch_hour.sh (polite download of one hour of sports files and the opening state), extract.py (keeping only the wanted markets of an hour), compute.py (book replay from snapshots and price changes, mirror for the token that is not stored, the best_bid_ask match check, fill-and-kill walk with fees, exits at +600 s, hold to resolution), driver.py (hour loop with worker processes, status log, resume), analyze.py (cluster bootstrap, halves, tables). Copy that code into studies/gaps/soccer_follow_books/ and change what the protocol changes: the market list (two football families instead of NHL), the event (trade prints against a stable level, section "The rule", instead of mid moves), the limit (most extreme print of the move), the liveness condition, the hour selection (sha1 order of candidate hours), the cells. Also read studies/gaps/leads_archive_replay/lead1/NOTES_IMPL.md: row_ordinal is numbered per event type, so rows are ordered by venue timestamp.',
  'Market list. Families come from studies/gaps/exchange_sweep_tapes/families.py applied to the lab gamma listing in data/gaps_calibration_map/listing/ (look at how studies/gaps/exchange_sweep_tapes/s1_select.py reads it). In-sample matches = gamma events that have at least one market in studies/gaps/exchange_sweep_tapes/sample_full.json.gz with fam soccer-top-ml or soccer-other-ml; everything else in those two families with a start time 2026-08-18 .. 2026-11-29 is out-of-sample. Where the listing lacks the match start time, matching delay or fee rate, pull the markets from gamma (closed=true included). Report how many matches and markets each set has.',
  'Steps. 1) Hashes, date -u, PROGRESS.md. 2) Market list and candidate hours (at least 5 out-of-sample matches in play), sha1 order. 3) Adapt the code; pilot on the first two hours of the sha1 order; check the replay match rate and look at three events by hand (prints, level, decision, order, fill). Write NOTES_IMPL.md before the main run. 4) Main run in sha1 order with 2 worker processes for the computing and one download at a time. 5) Analysis by the protocol: 24 cells per family, the decision cell, the five conditions each with its value, in-sample matches separately, fade control, unfilled events at an assumed fill, per-match and per-day tables. 6) results.md: decision per family first with every condition and its value; then the cells; then the attacks listed in the protocol, each answered with a number.',
  'Clock: 90 minutes of wall-clock time in total; take date -u at the start. The main run must be started within the first 35 minutes. At minute 70 stop the run (hours in progress may finish), analyse what is processed and write results.md; a partial run is a random sample of hours and is reported as such. Keep PROGRESS.md current so that the work can be resumed after an interruption. Leave no background process running when you return.',
  'Write to studies/gaps/soccer_follow_books/: results.md, NOTES_IMPL.md, PROGRESS.md, the code; small tables to studies/gaps/soccer_follow_books/out/ (git-ignored) including out/events.csv with one row per event of the decision cell; data to data/soccer_follow_books/. English, plain words, numbers with units. Return the structured result: one entry per family for the decision cell (interval95 as text, halves as "first / second" totals), hours as "candidate / processed", all_cells as a compact table, in_sample as the same decision-cell numbers on the in-sample matches.',
].join('\n\n')

function auditPrompt(r) {
  var fam = (r.families || []).map(function (f) { return f.family + ': ' + f.decision + ', filled ' + f.filled + ' events from ' + f.matches + ' matches, total ' + f.total_usd + ' USD, interval ' + f.interval95 + ', halves ' + f.halves }).join('\n')
  return [
    'Task: independent audit of a study you did not write. You are a sceptic with a fresh context: find out whether its decisions and numbers are true, and break them if they are not. The author was a smaller model working from reference code, so read the code as carefully as the numbers.',
    COMMON,
    'The study: studies/gaps/soccer_follow_books/ (protocol.md is frozen, sha256 16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d; results.md, NOTES_IMPL.md, code, out/events.csv; data in data/soccer_follow_books/). Checklist: docs/audit-checklist.md. The reference implementation the author adapted: studies/gaps/nhl_repricing_follow/ (its audit.md shows what an audit of this kind of rule found). Archive pitfalls: studies/gaps/leads_archive_replay/lead1/NOTES_IMPL.md.',
    'The author reported (status ' + r.status + '): ' + r.headline + '\n' + fam + '\nHours: ' + r.hours + '. Replay match rate: ' + r.replay_match_rate + '\nIn-sample: ' + r.in_sample + '\nFills and selection: ' + r.fills_and_selection + '\nFiles: ' + r.files,
    'Do, in this order. 1) Frozen files: hash and git diff of the protocol. 2) Independent reproduction with your own code in studies/gaps/soccer_follow_books/audit/ (do not import the author\'s functions): take the 6 processed hours with the smallest sha1(hour tag) that have at least one event in the author\'s decision cell (fix the list before opening per-event outputs), download them yourself, find the events from the prints by the protocol text, place the orders on your own book replay, value them; compare event by event (time, direction, limit, shares, cost, fee, exit value). 3) Re-aggregate out/events.csv with your own code: totals, bootstrap over matches, halves, top-match share, without the three best matches, every condition of the decision rule for each family. 4) Attacks: anything received after t0 + D used for the event or the limit; the family rule letting other sports or non-result markets in; in-sample matches leaking into the out-of-sample set; the mirror side (a down move must buy the other outcome at 1 - bid); fees on entry and exit; exits beyond the processed hours; recording gaps; a fill rate that depends on what happens next (filled events against unfilled at an assumed fill); the hour sample (is it the sha1 order without gaps). 5) Say what a 50 USD order following this rule live should expect per week, and what would have to be shown before any money.',
    'Clock: 45 minutes of wall-clock time; take date -u at the start; at minute 37 stop computing and write. Write studies/gaps/soccer_follow_books/audit.md (verdict first: HOLDS, WEAKENED, BROKEN or NOT_AUDITABLE; the corrected decision per family; each check with numbers); your code and small outputs in audit/; your data under data/soccer_follow_books/audit/. Return the structured result.',
  ].join('\n\n')
}

phase('Replay')
const replay = await agent(replayPrompt, { label: 'soccer:replay', phase: 'Replay', schema: REPLAY_SCHEMA, model: 'sonnet', effort: 'high' })
if (!replay) { log('soccer replay returned nothing, no audit'); return { replay: null, audit: null } }
phase('Audit')
const audit = await agent(auditPrompt(replay), { label: 'soccer:audit', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' })
return { replay: replay, audit: audit }
