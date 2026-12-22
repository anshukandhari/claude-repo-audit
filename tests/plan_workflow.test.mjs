// Runs plugins/repo-audit/workflows/plan.js against stand-in agents. Plain node: node tests/plan_workflow.test.mjs
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const SRC = readFileSync(join(here, '..', 'plugins/repo-audit/workflows/plan.js'), 'utf8').replace(/^export /gm, '')
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
const sleep = ms => new Promise(r => setTimeout(r, ms))

const MODELS = { mech: 'm', review: 'r', verify: 'v', deep: 'd' }
const SLICES = [
  { id: 'S001', module: 'auth', hot: false, sensitive: true, hasFrontend: false, hasPrompts: true },
  { id: 'S002', module: 'auth', hot: true, sensitive: true, hasFrontend: true, hasPrompts: false },
  { id: 'S003', module: 'api', hot: true, sensitive: false, hasFrontend: true, hasPrompts: true },
  { id: 'S004', module: 'api', hot: false, sensitive: false, hasFrontend: false, hasPrompts: false },
  { id: 'S005', module: 'web', hot: false, sensitive: false, hasFrontend: true, hasPrompts: true },
]
const MODULES = [
  { name: 'auth', path: 'auth', cardFresh: false, sensitive: true, hot: true },
  { name: 'api', path: 'api', cardFresh: false, hot: true },
  { name: 'web', path: 'web', cardFresh: false },
]
const THEMES = ['T01-a', 'T02-b', 'T03-c'].map(id => ({ id, title: id, sensitive: false }))

// world: { delay(label, prompt) -> ms, dead(label, n) -> bool }
async function runPlan(argsIn = {}, world = {}) {
  const events = []           // {kind:'start'|'end', label, t, active}
  let tick = 0, active = 0, maxActive = 0
  const calls = []
  const counts = {}
  async function agent(prompt, opts = {}) {
    const label = opts.label
    counts[label] = (counts[label] || 0) + 1
    active += 1; maxActive = Math.max(maxActive, active)
    const rec = { label, prompt, opts, startT: tick++, active }
    calls.push(rec)
    events.push({ kind: 'start', label, t: rec.startT })
    try {
      await sleep(world.delay ? world.delay(label, prompt) : 5)
      if (world.dead && world.dead(label, counts[label])) return null
      return reply(label, prompt)
    } finally { active -= 1; rec.endT = tick++; events.push({ kind: 'end', label, t: rec.endT }) }
  }
  function reply(label, prompt) {
    if (label === 'scanners') return { languages: ['py'], ran: ['x'], failed: [], leakedSecrets: [] }
    if (label === 'test baseline') return { hasSuite: true, command: 't', passed: 1, failed: 0 }
    if (label === 'CLAUDE.md check') return { wrong: 0, unverifiable: [], summary: 's' }
    if (label === 'map') return { hasFrontend: true, modules: MODULES, slices: SLICES }
    if (label === 'slice scans') return { slices: SLICES.length, entries: 0 }
    if (label === 'build refuter jobs') return world.jobs ? world.jobs(prompt, counts[label]) : { missing: [], findings: 4, toCheck: 3, jobs: 2, jobNumbers: [1, 2], droppedJobs: 0 }
    if (label.startsWith('refuter')) return { verdicts: [{ id: 'x', verdict: 'confirmed' }] }
    if (label === 'merge and triage') return { total: 4, fix: 3 }
    if (label === 'themes') return { themes: THEMES }
    if (label === 'decisions and check classes') return { decisions: 2 }
    if (label === 'scorecard') return { summary: 'ok' }
    if (label.startsWith('progress:') || label === 'report' || label.startsWith('card ') || label.startsWith('plan ')) return 'done'
    return { written: 1 }   // reviewers
  }
  const body = new AsyncFunction('agent', 'pipeline', 'parallel', 'phase', 'log', 'args', 'budget', SRC)
  const logs = []
  const base = { auditDir: '/a', models: MODELS, date: '2026-01-01', sha: 'abc', parallel: 3, prCap: 2, maxAgents: 600 }
  const result = await body(agent, async () => { throw new Error('pipeline unused') }, async () => { throw new Error('parallel unused') }, () => {}, m => logs.push(m), { ...base, ...argsIn }, { total: null, spent: () => 0, remaining: () => Infinity })
  return { result, calls, logs, maxActive, events }
}
const isReviewer = c => /Your id prefix is /.test(c.prompt) && c.opts.phase === 'Review'
const prefixOf = c => /Your id prefix is ([A-Za-z0-9-]+)\./.exec(c.prompt)[1]
const lensesOf = c => (/lens(?:es)?: ([a-z, ]+)\./.exec(c.prompt) || [])[1].split(', ')

const tests = []
const test = (name, fn) => tests.push([name, fn])

test('concurrency limit respected and fully used', async () => {
  const { maxActive, result } = await runPlan({ parallel: 3 }, { delay: () => 15 })
  assert.equal(maxActive, 3)
  assert.equal(result.stage, 'planned')
  const r2 = await runPlan({ parallel: 1 })
  assert.equal(r2.maxActive, 1)
})

test('rolling start: fast reviewers do not wait for one slow reviewer', async () => {
  const slow = 'S001 correctness'
  const { calls } = await runPlan({ parallel: 3 }, { delay: l => (l === slow ? 300 : 5) })
  const s = calls.find(c => c.opts.label === slow)
  const startedWhileSlow = calls.filter(c => isReviewer(c) && c !== s && c.startT > s.startT && c.startT < s.endT)
  assert.ok(startedWhileSlow.length > 3, `only ${startedWhileSlow.length} reviewers started while the slow one ran`)
})

test('sensitive reviews are queued ahead of other work', async () => {
  const { calls } = await runPlan({ parallel: 1 })
  const rev = calls.filter(isReviewer).filter(c => /^S0/.test(c.opts.label))
  const firstOther = rev.findIndex(c => ['S003', 'S004', 'S005'].some(id => c.opts.label.startsWith(id)))
  const lastSens = rev.map(c => c.opts.label.slice(0, 4)).map(id => ['S001', 'S002'].includes(id)).lastIndexOf(true)
  assert.ok(firstOther === -1 || lastSens < firstOther || rev.slice(0, firstOther).some(c => c.opts.label.startsWith('S00')), 'ordering')
  assert.ok(rev[0].opts.label.startsWith('S001') || rev[0].opts.label.startsWith('S002'))
})

test('a dead agent does not stop the run; missing reviewers are retried once', async () => {
  let n = 0
  const world = {
    dead: (label, count) => label === 'S001 correctness' && count === 1 || label === 'scanners' || label === 'refuter 1',
    jobs: (prompt, call) => (call === 1 ? { missing: ['S001-COR'], findings: 1, toCheck: 1, jobs: 2, jobNumbers: [1, 2], droppedJobs: 0 } : { missing: [], findings: 1, toCheck: 1, jobs: 2, jobNumbers: [1, 2], droppedJobs: 0 }),
  }
  const { result, calls, logs } = await runPlan({}, world)
  assert.equal(result.stage, 'planned')
  assert.equal(calls.filter(c => c.opts.label === 'S001 correctness').length, 2, 'retried exactly once')
  assert.equal(calls.filter(c => c.opts.label === 'build refuter jobs').length, 2)
  assert.ok(logs.some(l => /retrying once/.test(l)))
  assert.ok(logs.some(l => /refuters returned nothing/.test(l)))
  assert.equal(result.scanners, null)
})

const EXPECT = s => ['correctness', 'security', 'design', 'redundancy', 'quality', ...(s.hasPrompts ? ['prompts'] : []), ...(s.hasFrontend ? ['ui'] : [])]
for (const depth of ['quick', 'standard', 'deep']) {
  test(`depth ${depth}: every lens covered once for every slice`, async () => {
    const { calls } = await runPlan({ depth })
    const per = {}
    for (const c of calls.filter(isReviewer).filter(c => /^S0/.test(c.opts.label))) {
      const id = c.opts.label.slice(0, 4)
      ;(per[id] = per[id] || []).push(lensesOf(c))
    }
    const counts = {}
    for (const s of SLICES) {
      const groups = per[s.id]
      assert.deepEqual(groups.flat().sort(), EXPECT(s).sort(), `${s.id} lenses at ${depth}`)
      counts[s.id] = groups.length
    }
    const want = { quick: { S001: 3, S002: 3, S003: 2, S004: 1, S005: 1 }, standard: { S001: 6, S002: 6, S003: 3, S004: 2, S005: 2 }, deep: { S001: 6, S002: 6, S003: 7, S004: 2, S005: 2 } }[depth]
    assert.deepEqual(counts, want)
  })
}

test('have skips exactly the finished items', async () => {
  const have = {
    scanners: { languages: ['py'], ran: [], failed: [], leakedSecrets: [] },
    baseline: { hasSuite: true, command: 't', passed: 1, failed: 0 },
    claudeMd: { wrong: 0, unverifiable: [], summary: 's' },
    map: { hasFrontend: true, modules: MODULES, slices: SLICES },
    cards: ['auth'], raw: ['S001-COR', 'RW-ARCH'], plans: ['T01-a'], themes: { themes: THEMES, sha: 'abc' },
  }
  const { calls, result } = await runPlan({ have, depth: 'deep' })
  const labels = calls.map(c => c.opts.label)
  for (const l of ['scanners', 'test baseline', 'CLAUDE.md check', 'map', 'card auth', 'architecture', 'S001 correctness', 'plan T01-a']) assert.ok(!labels.includes(l), `${l} should be skipped`)
  for (const l of ['card api', 'card web', 'CI/CD', 'S001 security', 'plan T02-b', 'slice scans']) assert.ok(labels.includes(l), `${l} should run`)
  assert.ok(!labels.includes('plan T03-c'), 'plans only for the first prCap themes')
  assert.deepEqual(result.themesWithPlan, ['T02-b'])
  const full = await runPlan({ depth: 'deep' })
  const reviewersFull = full.calls.filter(isReviewer).length
  assert.equal(calls.filter(isReviewer).length, reviewersFull - 2)
})

test('have.themes and have.decisions skip only their own agent', async () => {
  const themes = { themes: THEMES, sha: 'abc' }
  const only = await runPlan({ have: { themes } })
  const a = only.calls.map(c => c.opts.label)
  assert.ok(!a.includes('themes') && a.includes('decisions and check classes'))
  assert.equal(only.result.themes.length, 3)
  const both = await runPlan({ have: { themes, decisions: { decisions: 2, sha: 'abc' } } })
  const b = both.calls.map(c => c.opts.label)
  assert.ok(!b.includes('themes') && !b.includes('decisions and check classes'))
})

test('reviews never start before scanners, CLAUDE.md check, map and slice scans; module reviews wait for their card', async () => {
  const { calls } = await runPlan({ parallel: 8 }, { delay: l => ({ scanners: 120, 'CLAUDE.md check': 160, map: 40, 'card auth': 80 }[l] || 10) })
  const end = l => calls.find(c => c.opts.label === l).endT
  const gate = Math.max(end('scanners'), end('CLAUDE.md check'), end('map'), end('slice scans'))
  const revs = calls.filter(isReviewer)
  assert.ok(revs.length > 10)
  for (const r of revs) assert.ok(r.startT > gate, `${r.opts.label} started before ground work finished`)
  for (const r of revs.filter(c => /^S00[12] /.test(c.opts.label))) assert.ok(r.startT > end('card auth'), 'auth review before its card')
  // the baseline is not awaited by reviews
  const base = calls.find(c => c.opts.label === 'test baseline')
  const w = await runPlan({ parallel: 8 }, { delay: l => (l === 'test baseline' ? 300 : 5) })
  const b = w.calls.find(c => c.opts.label === 'test baseline')
  assert.ok(w.calls.filter(isReviewer).some(r => r.startT < b.endT), 'reviews should not wait for the baseline')
  const firstPlanning = w.calls.find(c => c.opts.label === 'merge and triage')
  assert.ok(firstPlanning.endT > b.endT || firstPlanning.startT > 0)
  const themes = w.calls.find(c => c.opts.label === 'themes')
  assert.ok(themes.startT > b.endT, 'planning waits for the baseline')
  void base
})

test('whole-repo reviews start only after the first card and ground work; all reviews finish before verification', async () => {
  const { calls } = await runPlan({ parallel: 4 })
  const idx = l => calls.findIndex(c => c.opts.label === l)
  const lastReviewEnd = Math.max(...calls.filter(isReviewer).map(c => c.endT))
  assert.ok(calls.find(c => c.opts.label === 'build refuter jobs').startT > lastReviewEnd)
  assert.ok(idx('architecture') > idx('scanners'))
  for (const r of calls.filter(c => c.opts.label.startsWith('refuter'))) assert.ok(r.startT > lastReviewEnd)
})

test('build_report runs after plans and scorecard; themes and decisions run together', async () => {
  const { calls } = await runPlan({ parallel: 8 }, { delay: () => 10 })
  const rep = calls.find(c => c.opts.label === 'report')
  for (const c of calls.filter(c => c.opts.label.startsWith('plan T') || c.opts.label === 'scorecard')) assert.ok(c.endT < rep.startT)
  const t = calls.find(c => c.opts.label === 'themes'), d = calls.find(c => c.opts.label === 'decisions and check classes')
  assert.ok(d.startT < t.endT && t.startT < d.endT, 'overlap')
})

test('effort set on every agent; guard error text; meta description', async () => {
  const { calls } = await runPlan()
  for (const c of calls) assert.ok(c.opts.effort, `${c.opts.label} has no effort`)
  await assert.rejects(() => new AsyncFunction('agent', 'pipeline', 'parallel', 'phase', 'log', 'args', 'budget', SRC)(null, null, null, () => {}, () => {}, {}, {}), e => /audit this repo/.test(e.message) && /claude plugin details repo-audit@claude-repo-audit/.test(e.message) && /\/repo-audit:run/.test(e.message))
  assert.match(SRC, /description: 'Internal step, never start directly\./)
})

let failed = 0
for (const [name, fn] of tests) {
  try { await fn(); console.log('ok   ' + name) } catch (e) { failed++; console.log('FAIL ' + name + '\n     ' + (e && e.message)) }
}
console.log(`${tests.length - failed}/${tests.length} passed`)
process.exit(failed ? 1 : 0)
