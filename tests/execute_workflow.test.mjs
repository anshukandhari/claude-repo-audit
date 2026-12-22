// Runs plugins/repo-audit/workflows/execute.js with stand-in agents.
// Usage: node tests/execute_workflow.test.mjs
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import assert from 'node:assert/strict'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const src = readFileSync(join(root, 'plugins/repo-audit/workflows/execute.js'), 'utf8').replace(/^export /gm, '')
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
const body = new AsyncFunction('args', 'agent', 'pipeline', 'parallel', 'phase', 'log', src)

const sleep = ms => new Promise(r => setTimeout(r, ms))
const M = { mech: 'mech', deep: 'deep', review: 'review', verify: 'verify' }
const baseArgs = (over = {}) => ({
  auditDir: '/a', repoRoot: '/r', models: M, defaultBranch: 'main', date: '2026-01-01',
  fixParallel: 2, themes: [], ...over,
})

// behave(label, prompt, opts) -> {ms, result} | {ms, throws} ; defaults below
async function exec(args, behave = () => ({})) {
  const events = []   // {label, kind: 'start'|'end', t}
  let tick = 0
  let live = 0, maxLive = 0
  const agent = async (prompt, opts = {}) => {
    const label = opts.label
    const b = behave(label, prompt, opts) || {}
    events.push({ label, kind: 'start', t: tick++, opts })
    const isTheme = /^(plan|fix|review) /.test(label)
    if (isTheme) { live++; maxLive = Math.max(maxLive, live) }
    await sleep(b.ms ?? 5)
    if (isTheme) live--
    events.push({ label, kind: 'end', t: tick++ })
    if (b.throws) throw new Error('boom')
    if ('result' in b) return b.result
    if (label.startsWith('progress')) return 'ok'
    if (label.startsWith('plan')) return 'planned'
    if (label.startsWith('foundation')) return { ok: true, pr: 'F1', merged: false }
    if (label.startsWith('guardrails')) return { ok: true, pr: 'G1' }
    if (label.startsWith('scorecard')) return { summary: 's', issue: 'I1' }
    return { ok: true, pr: `pr-${label.split(' ')[1]}` }
  }
  const res = await body(args, agent, null, null, () => {}, () => {})
  const at = (label, kind) => events.find(e => e.label === label && e.kind === kind)?.t
  return { res, events, at, maxLive, labels: events.filter(e => e.kind === 'start').map(e => e.label) }
}

const th = (...ids) => ids.map(id => ({ id, title: `T ${id}` }))
let n = 0
const test = async (name, fn) => { await fn(); n++; console.log('ok -', name) }

await test('guard message when started directly', async () => {
  await assert.rejects(() => exec(undefined), e => /audit this repo/.test(e.message) && /continue the audit/.test(e.message) && /claude plugin details repo-audit@claude-repo-audit/.test(e.message) && /restart/.test(e.message))
})

await test('rolling concurrency: next theme starts when a slot frees, limit respected', async () => {
  const dur = { a: 120, b: 10, c: 10, d: 10 }
  const r = await exec(baseArgs({ themes: th('a', 'b', 'c', 'd') }), (label) => {
    const m = /^(?:fix|review) (\w)/.exec(label)
    return m ? { ms: dur[m[1]] } : {}
  })
  assert.ok(r.maxLive <= 2, `max live ${r.maxLive}`)
  assert.equal(r.maxLive, 2)
  // c starts before a's fix ends (rolling), which a batch of 2 would not allow
  assert.ok(r.at('fix c', 'start') < r.at('fix a', 'end'))
  assert.ok(r.at('fix d', 'start') < r.at('fix a', 'end'))
  // list order
  assert.ok(r.at('fix a', 'start') < r.at('fix b', 'start') && r.at('fix b', 'start') < r.at('fix c', 'start'))
  assert.equal(r.res.opened, 4)
})

await test('review always after its fix; retry runs fix again then second review once', async () => {
  let reviews = 0
  const r = await exec(baseArgs({ themes: th('a', 'b') }), (label) => {
    if (label === 'review a') { reviews++; return { result: { ok: false, note: 'bad' } } }
    if (label === 'review a (2)') return { result: { ok: true, pr: 'pr-a2' } }
  })
  for (const id of ['a', 'b']) assert.ok(r.at(`fix ${id}`, 'end') < r.at(`review ${id}`, 'start'))
  assert.ok(r.at('review a', 'end') < r.at('fix a again', 'start'))
  assert.ok(r.at('fix a again', 'end') < r.at('review a (2)', 'start'))
  assert.equal(r.res.themes.find(t => t.id === 'a').pr, 'pr-a2')
  assert.ok(!r.labels.includes('review a (3)'))
  assert.ok(!r.labels.includes('review b (2)'))
})

await test('plan runs inside the chain only for needsPlan themes, before its fix', async () => {
  const r = await exec(baseArgs({ themes: [{ id: 'a', title: 'A', needsPlan: true }, { id: 'b', title: 'B' }] }))
  assert.ok(r.at('plan a', 'end') < r.at('fix a', 'start'))
  assert.ok(!r.labels.includes('plan b'))
  // b's fix may start before a's plan finishes (no barrier)
})

await test('foundation and guardrails run alongside fixes when not gated', async () => {
  const r = await exec(baseArgs({ themes: th('a') }), (label) => (label === 'foundation PR' ? { ms: 80 } : {}))
  assert.ok(r.at('fix a', 'start') < r.at('foundation PR', 'end'), 'fix did not wait for foundation')
  assert.ok(r.at('guardrails PR', 'start') < r.at('foundation PR', 'end'), 'guardrails did not wait')
  assert.equal(r.res.guardrails.pr, 'G1')
})

await test('waiting case: mergeFoundation makes fixes wait for the foundation', async () => {
  const r = await exec(baseArgs({ themes: th('a', 'b'), mergeFoundation: true }), (label) =>
    label === 'foundation PR' ? { ms: 60, result: { ok: true, pr: 'F1', merged: true } } : {})
  assert.ok(r.at('foundation PR', 'end') < r.at('fix a', 'start'))
  assert.ok(r.at('foundation PR', 'end') < r.at('fix b', 'start'))
  assert.equal(r.res.foundationMerged, true)
  assert.deepEqual(r.res.waitingForFoundation, [])
  assert.equal(r.res.opened, 2)
  // the foundation prompt keeps the single allowed merge
  const p = []
  await exec(baseArgs({ mergeFoundation: true }), (l, prompt) => { if (l === 'foundation PR') p.push(prompt); return {} })
  assert.match(p[0], /gh pr merge --squash/)
  assert.match(p[0], /HARD RULES/)
})

await test('blocked case: no test suite and foundation not merged -> nothing fixed, all queued, no guardrails', async () => {
  const r = await exec(baseArgs({ themes: th('a', 'b'), needsTestSetup: true }))
  assert.ok(!r.labels.some(l => /^(fix|review) /.test(l)))
  assert.ok(!r.labels.includes('guardrails PR'))
  assert.deepEqual(r.res.waitingForFoundation, ['a', 'b'])
  assert.equal(r.res.opened, 0)
  // with a merged foundation, fixes run after it
  const r2 = await exec(baseArgs({ themes: th('a'), needsTestSetup: true }), (l) =>
    l === 'foundation PR' ? { result: { ok: true, pr: 'F', merged: true } } : {})
  assert.ok(r2.at('foundation PR', 'end') < r2.at('fix a', 'start'))
  assert.equal(r2.res.opened, 1)
  assert.ok(r2.labels.includes('guardrails PR'))
})

await test('have.done: finished themes, foundation and guardrails are skipped but still reported', async () => {
  const have = { done: {
    a: { ok: true, pr: 'pr-old-a' }, b: { ok: false, note: 'no' },
    foundation: { ok: true, pr: 'F-old', merged: false }, guardrails: { ok: true, pr: 'G-old' },
  } }
  const r = await exec(baseArgs({ themes: th('a', 'b'), have }))
  assert.ok(!r.labels.includes('fix a') && !r.labels.includes('review a'))
  assert.ok(r.labels.includes('fix b'))
  assert.ok(!r.labels.includes('foundation PR') && !r.labels.includes('guardrails PR'))
  const a = r.res.themes.find(t => t.id === 'a')
  assert.equal(a.ok, true); assert.equal(a.pr, 'pr-old-a')
  assert.equal(r.res.themes.length, 2)
  assert.equal(r.res.foundation.pr, 'F-old')
  assert.equal(r.res.guardrails.pr, 'G-old')
})

await test('dead agent (null or throw) does not stop the others', async () => {
  const r = await exec(baseArgs({ themes: th('a', 'b', 'c'), fixParallel: 1 }), (label) => {
    if (label === 'fix a') return { result: null }
    if (label === 'review b') return { throws: true }
  })
  assert.equal(r.res.themes.length, 3)
  assert.equal(r.res.themes.find(t => t.id === 'a').ok, false)
  assert.equal(r.res.themes.find(t => t.id === 'b').ok, false)
  assert.equal(r.res.themes.find(t => t.id === 'c').ok, true)
  assert.ok(r.labels.includes('scorecard, report, tracking issue'))
})

await test('progress markers: in order, never block the work', async () => {
  const r = await exec(baseArgs({ themes: th('a') }), (label) => (label.startsWith('progress') ? { ms: 100 } : {}))
  const marks = r.labels.filter(l => l.startsWith('progress'))
  assert.deepEqual(marks, ['progress: foundation', 'progress: fix', 'progress: guardrails', 'progress: report'])
  // sequential: each marker ends before the next starts
  for (let i = 1; i < marks.length; i++) assert.ok(r.at(marks[i - 1], 'end') < r.at(marks[i], 'start'))
  // work did not wait for the slow first marker
  assert.ok(r.at('fix a', 'start') < r.at('progress: foundation', 'end'))
})

await test('prompts: lock wrapper, background waits, affected tests, full suite once, revert check, effort', async () => {
  const seen = {}
  const r = await exec(baseArgs({ themes: [{ id: 'a', title: 'A', needsPlan: true }] }), (label, prompt, opts) => { seen[label] = { prompt, opts } })
  const rules = seen['fix a'].prompt
  assert.match(rules, /python3 \/a\/\.repo-audit\/ref\/with_lock\.py \/r\/\.claude\/worktrees\/\.ra-test\.lock -- <command>/)
  assert.match(rules, /background/)
  assert.match(rules, /retry/)
  assert.match(rules, /Never merge, never push to main/)
  assert.doesNotMatch(rules, /flock/)
  assert.match(rules, /Do NOT run the full suite/)
  assert.match(seen['review a'].prompt, /FULL test suite once/)
  assert.match(seen['review a'].prompt, /ONLY the new tests: they must FAIL/)
  assert.match(seen['guardrails PR'].prompt, /never check anything out in \/a/)
  assert.equal(seen['plan a'].opts.effort, 'high')
  assert.equal(seen['fix a'].opts.effort, 'medium')
  assert.equal(seen['review a'].opts.effort, 'high')
  assert.equal(seen['progress: fix'].opts.effort, 'low')
  assert.ok(r.res.opened === 1)
})

console.log(`${n} tests passed`)
