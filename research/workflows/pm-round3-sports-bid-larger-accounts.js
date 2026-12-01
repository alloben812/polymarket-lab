export const meta = {
  name: 'pm-round3-sports-bid-larger-accounts',
  description: 'R3-02 addendum 1: the post-game resting bid for accounts of 1,000, 5,000 and 20,000 USD on the data of the main run; Sonnet executor, independent Opus audit',
  phases: [
    { title: 'Measure', detail: 'Sonnet executor, no downloads', model: 'sonnet' },
    { title: 'Audit', detail: 'independent Opus auditor with own code', model: 'opus' },
  ],
}
const ROOT = '/home/user/polymarket-lab'
const DIR = `${ROOT}/studies/gaps/round3/r02_sports_postgame_bid`
const EXEC_SCHEMA = { type: 'object', required: ['label', 'numbers', 'tape_reading', 'check_against_main_run', 'deviations', 'files', 'minutes_spent'], properties: {
  label: { type: 'string', description: 'WORTH A PAPER RUN, NOT WORTH IT or UNCLEAR, then one sentence' },
  numbers: { type: 'string', description: 'for each account size the best cell: USD a day, yield in percent a day, orders taken and filled, peak capital, halves, losing fills' },
  tape_reading: { type: 'string', description: 'the 5 s match check value and which reading decides' },
  check_against_main_run: { type: 'string' }, deviations: { type: 'string' }, files: { type: 'string' }, minutes_spent: { type: 'number' } } }
const AUDIT_SCHEMA = { type: 'object', required: ['verdict', 'label_from_own_numbers', 'findings', 'corrected_numbers'], properties: {
  verdict: { type: 'string', description: 'HOLDS, WEAKENED or FAILS' }, label_from_own_numbers: { type: 'string' },
  findings: { type: 'array', items: { type: 'string' } }, corrected_numbers: { type: 'string' } } }

phase('Measure')
const r = await agent(`You are the executor of one pre-registered addendum in the repository ${ROOT} (research on Polymarket; no trading, no orders, no keys).

Frozen rules, read all completely first: ${DIR}/addendum_1.md (the rule of this run), ${DIR}/protocol.md with the coordinator's rulings at its end (the event, order, queue and fill rules that stay unchanged), ${ROOT}/studies/gaps/round2/COMMON.md and ${ROOT}/studies/gaps/round1/COMMON.md. You edit none of them, change no threshold and add no variant. Record the sha256 of addendum_1.md and protocol.md with the time from \`date -u\` at the start and at the end.

The main run is in ${DIR}/ (NOTES_IMPL.md, results.md, scripts, out/) with its data in ${ROOT}/data/r02_sports_postgame_bid/; its independent audit is in ${DIR}/audit/ (read audit.md: it explains the 2 s clock offset between the archive and the data API and which tapes are on disk). Nothing is fetched: use only what is on disk.

Work in ${DIR}/add1/ (scripts, NOTES_ADD1.md, results_add1.md, out/). Order of work:
1. Write NOTES_ADD1.md with every implementation decision the addendum leaves open BEFORE computing any number for an account above 200 USD, and save a copy as NOTES_ADD1.frozen.md.
2. Reproduce the main run's 200 USD account under reading T1 first (0.781 / 0.601 / 0.434 / 0.254 USD a day at 50 USD per order); if you cannot, stop and report why.
3. Redo the tape match check with the 5 s window and decide which reading holds, as the addendum says. Then compute every cell and every number the addendum lists, write results_add1.md with the label first, then the tables, then what would make it untrustworthy. One row per order per cell goes to out/ (csv under 1 MB each; split if needed).

Limits: budget 45 minutes by \`date -u\`; after 35 minutes stop computing and write up what you have. One process, at most 2.5 GB of RAM (the hour extracts are large pickles: one at a time), at most 0.5 GB of new files. No network requests at all. Never delete files of other runs. Do not run git commit or git push. No wallet addresses, personal data or home paths in any file.

Return the structured result. Numbers in it must be copied from your tables.`, { label: 'measure:R3-02-add1', phase: 'Measure', schema: EXEC_SCHEMA, model: 'sonnet', effort: 'high' })

phase('Audit')
const a = r ? await agent(`You are the independent auditor of one pre-registered addendum in ${ROOT}. You did not write the code and you owe the executor nothing.

Frozen rules: ${DIR}/addendum_1.md, ${DIR}/protocol.md with its rulings, ${ROOT}/studies/gaps/round2/COMMON.md. The executor's work: ${DIR}/add1/ . The main run and its audit: ${DIR}/ and ${DIR}/audit/ (your predecessor's scripts a1..aN are there; you may reuse the auditor's own code, never the executor's functions). The executor reported: label "${r.label}"; numbers: ${r.numbers}; tape reading: ${r.tape_reading}; deviations: ${r.deviations}.

Your job: decide whether the label follows from the addendum and the data.
- Check that addendum_1.md and protocol.md are unchanged since the commits that carry them (git log, git diff, sha256).
- Recompute with your OWN code in ${DIR}/add1/audit/ the cells that decide the label: for each account size the cell the executor names as best, and one other cell fixed by a hash before you look at values. Check the capital rule (reserved amounts, the return of capital at closedTime, peak capital), the tape reading, the scaling of Part S and Part F, the halves, and that losing fills are in the totals.
- Say how wide the uncertainty is with so few fills, and what one more or one fewer fill does to the label.
- Write add1/audit.md: verdict first (HOLDS, WEAKENED or FAILS), then what matched, then each finding with its size, then what is safe to say and what is not.

Limits: budget 25 minutes by \`date -u\`. One process, at most 2.5 GB of RAM. No network requests. Do not edit the executor's files or the frozen files. Do not run git commit or git push.

Return the structured result.`, { label: 'audit:R3-02-add1', phase: 'Audit', schema: AUDIT_SCHEMA, model: 'opus', effort: 'high' }) : null
return { id: 'R3-02-add1', measure: r, audit: a }
