# repo-audit

Audits a whole repository through seven lenses, has a second agent try to disprove every finding, plans the fixes, and after one approval fixes them test-first and opens pull requests. It never merges anything and never touches your own checkout: it works in separate working copies under `.claude/worktrees/`.

Install in one step (Claude Code 2.1.334 or later):

```
/plugin install repo-audit --marketplace anshukandhari/claude-repo-audit
```

## The run

1. **Questions** (2 minutes, dialogs): scope, whether to review the screens in a browser.
2. **Planning** (hours, unattended, read-only): scanners, test baseline, CLAUDE.md check and map (run together), module cards, lens reviews (a module's reviews start as soon as its card is ready), blind refutation, triage by fixed rules, fix plans, scorecard, report.
3. **Approval** (dialogs): leaked keys, the corrected CLAUDE.md, which fix plans to run, architecture and UI proposals.
4. **Fixing** (hours, unattended): each approved plan in its own working copy: tests that pin today's behaviour, a failing test per bug, the smallest fix, full checks, review by a second agent, pull request. Then a guardrails pull request, the before/after scorecard, the report and a tracking issue.

## Starting it and following it

Nobody needs a command. In Claude Code, inside the repository, say **"audit this repo"**. Other things people say:

| Say | What happens |
|---|---|
| "Audit this repo" | Starts a run, or continues one that is under way |
| "How is the audit going?" | The progress card: every stage, the current one, how much of it is done, time spent, a rough time left |
| "What is the audit waiting on?" | The pending decisions, as dialogs |
| "Continue the audit" | Picks up where it stopped: after an interruption, after a usage limit, or for the queued fixes. No re-audit |
| "Carry out proposal 2" | One approved architecture proposal, in small steps |
| "Review the folder layout" | Checks the folder structure against the stack's own conventions and, only where it pays, proposes a target layout. Changes nothing |
| "Carry out the layout proposal" | The approved folder layout, moved in small steps |

The slash commands `/repo-audit:run`, `:status`, `:decide`, `:layout` and `:restructure` (with a number, or `L` for the layout) do the same.

The progress card looks like this:

```
REPO AUDIT PROGRESS
===================
Time since start: 1 h 35 min

  [x] Questions  (2 min)
  [x] Ground work: scanners, tests, CLAUDE.md check, map  (35 min)
  [>] Review through the lenses   <-- now
        [######..................] 10 of 40 reviewers (25%)
        42 min in this stage; about 2 h 06 min left in it (rough)
  [ ] Verify: try to disprove each finding
  [ ] Triage and fix plans
  [ ] Approval
  [ ] Foundation pull request
  [ ] Fixes, test-first
  [ ] Guardrails pull request
  [ ] Scorecard, report, tracking issue
  [ ] Done
```

It is computed from files the run has written, so it is exact about what is done. The time left covers the current stage only and assumes the same pace; later stages cannot be sized until they start.

## Lenses

| Lens | Covers |
|---|---|
| correctness | wrong results, reliability, your own conventions |
| security | vulnerabilities, personal and bank data |
| design | structure, performance |
| redundancy | duplication, dead code |
| quality | tests, docs |
| prompts | AI prompts and model calls (only where present) |
| ui | internal screens (only where present); optionally in a real browser |

Plus four whole-repo reviews: architecture (with cost and speed), CI/CD, database, dependencies.

## Folder layout (on demand)

Folder structure needs judging about once per repository, not on every audit, so it is a separate command: say **"review the folder layout"** (`/repo-audit:layout`). It changes nothing in the repository.

1. **Propose.** The strongest model detects the stack and its versions, and proposes moves only where the current layout costs something today: tests not collected, files shipped that should not be, tool configs that miss files, two conventions for one thing. Every move cites its source: what the tooling requires, the repository's own majority convention (with counts), or the framework's official docs for the version in use. Unofficial "standard layouts" and plain "best practice" do not count. "The layout is fine" is a valid answer.
2. **Criticise.** A second agent sees only the target tree and the moves, never the reasoning, starts from "every move is churn", re-checks each claimed cost, and searches for every reference to the moved paths itself. Moves it rejects are dropped.
3. **Dry run.** The surviving moves are applied in a throwaway copy, and build, type check, lint, the number of tests collected, the route list, the packaged files and the migration check are compared before and after. Moves that break something are left out. If the dry run cannot be done, the result says so plainly.
4. **Decide.** One decision, "L", default "Not now". If approved, "carry out the layout proposal" (`/repo-audit:restructure L`) moves the folders in small pull requests: moves only, never mixed with content changes; every invariant must match the baseline after each step; shims for widely imported paths; it asks first if open pull requests touch the moved paths.

Paths that are behaviour, not just location (file-based routes, Django app labels, task names, dotted import strings in configs, public import paths) are marked needs-owner. Generated code is regenerated, never moved. References outside the repository (hosting settings, error trackers, other repositories) go on a checklist in each pull request. After the layout pull requests are merged, run a fresh audit before continuing queued fixes.

## Settings

Change them with `/plugin configure repo-audit`.

| Setting | Default | Meaning |
|---|---|---|
| Model preset | balanced | Which models do which work (below) |
| Review depth | standard | How many reviewers share each slice's lenses: `quick`, `standard` or `deep` (table below). Every depth covers every lens; applies to the next new audit |
| Agents at once | 16 (max 32) | The main speed setting. Lower is gentler on the machine and reaches the usage limit later. Total usage is the same |
| Maximum agents per run | 600 | If the repo needs more, risky and busy code goes first and the rest waits. Raise it (up to 950) for large repos |
| Fix pull requests per run | 30 (max 60) | The rest stay queued; run again after merging |
| Fixes at once | 3 (max 6) | Fixes running at the same time. The fixer runs only the affected tests; the reviewer runs the full suite once. Raise it only if your tests can run side by side |
| Approval before fixing | ask | `policy` skips the approval dialogs and follows the policy rules |

Claude Code has its own ceiling on agents at once: 16, or fewer on a machine with few CPUs. Values above it only help after raising that ceiling with the environment variable `CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS` (1 to 256, Claude Code 2.1.269 or later). Managed settings line, so every machine gets it:

```json
{ "env": { "CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS": "32" } }
```

At the start of a run the plugin checks the machine's CPU count and says in one line if the ceiling is probably below your "Agents at once" setting.

When a stopped run is continued, it keeps the settings it started with, except "Agents at once" and "Fixes at once", which take your current values. Other changes apply to the next new audit.

### Review depth

| Reviewers per slice | quick | standard (default) | deep |
|---|---|---|---|
| Sensitive code | 3 | one per lens | one per lens |
| Busy code (top third by recent commits) | 2 | 3 | one per lens |
| Other code | 1 | 2 | 2 |

All lenses are covered at every depth; fewer reviewers carry more lenses each. Refutation and fix review do not change.

## What changed in 1.3.0 (speed)

- Work no longer waits in batches for the slowest agent: a rolling queue starts the next agent as soon as a slot frees.
- Scanners, the test baseline, the CLAUDE.md check and the map run together; a module's reviews start as soon as its card is ready. Scanners themselves run in parallel.
- Reviewers read only their own slice's scanner findings and return a count; refuters get several claims from the same file at once (critical findings still get two independent refuters).
- Fix plans, fixing and review run as one chain per theme; the fixer runs affected tests only.
- A continued run finds finished work on disk and skips it, also after a restart.
- `progress.py <audit> timings` (ask "how long did each stage take?") prints time per stage to compare runs.

No speed-up is promised. Only a simulation with assumed run times exists; it has not been measured on a real repository.

## Model guide

You do not pick models during a run. The preset decides, and `/model` only affects the conversation you type in.

| Work | balanced | quality | economy |
|---|---|---|---|
| Architecture review, grouping findings, fix plans | Fable | Fable | Opus |
| Refuting findings, reviewing fixes, anything on sensitive paths | Opus | Opus | Opus |
| Lens reviewers, routine fixes | Sonnet | Opus | Sonnet |
| Running tools, summarising output | Haiku | Haiku | Haiku |

- **balanced**: the default. Right for most runs.
- **quality**: when limits do not matter and the repo is critical. Several times the usage.
- **economy**: when the Fable weekly allowance is short.

Two rules hold in every preset: the model that checks a fix is at least as strong as the one that wrote it, and Haiku never writes a fix.

## What needs a person

- Changing leaked passwords and keys at the provider.
- Approving the corrected CLAUDE.md and the fix plans (unless approval is `policy`).
- Approving architecture, UI and folder layout proposals. Blank means no.
- Deciding whether the plugin may merge one pull request by itself. This is asked only when the repository has no working tests: the first pull request then adds a test setup, and fixes can only build on it once it is merged. If you say no, you merge it and say "continue the audit". Nothing else is ever merged automatically.
- Merging everything else. Pull requests labelled `needs-owner` touch login, money, the database, deployment, AI prompts or the Claude config.
- Once per repository, in GitHub: a ruleset on the main branch requiring a pull request, one approval, code-owner review and the checks the guardrails pull request lists. Until then the `needs-owner` label blocks nothing.

## Working unattended

Auto mode alone may not be enough. Claude Code does not treat a workflow's instructions as your own request when auto mode judges an agent's action, so pushes and pull requests could be refused or wait for approval. At the start of a run the plugin therefore offers to pre-approve a short list of commands for that repository on that machine (`reference/permissions.json`: pushing to its own `repo-audit/` branches, opening pull requests and issues, installing tools). It writes them to `.claude/settings.local.json`. Whether this list is complete is one of the things the first one-folder trial shows.

Fixes run three at a time by default ("Fixes at once"), and full test runs take turns, so working copies do not fight over one local database or port.

## Other Claude Code commands that fit

- `/steward`: after the pull requests are open, type it on a fix branch to have Claude keep that pull request green (conflicts, failing checks, review comments) until merged. Only you can start it; the plugin cannot. It never merges.
- `/schedule`: run "what changed since the last audit" on a timetable as a cloud scheduled task.
- `/fast`: faster output at a higher price, billed as extra usage credits. Does not change how many agents run.

## What everyone on the repository can read

Confirmed findings, including unfixed critical ones, are written to `docs/audit/findings.md` and the tracking issue. Anyone with access to the repository can read them. This is deliberate; if that ever changes, restrict the issue and keep `docs/audit/` out of the foundation pull request.

## Where things are

| Path (inside `.claude/worktrees/repo-audit/`) | What |
|---|---|
| `docs/audit/report.html` | The report, with the scorecard |
| `docs/audit/DECISIONS.json` / `.md` | What is waiting for a decision |
| `docs/audit/findings.md` | Every confirmed finding |
| `docs/audit/plans/` | The fix plans |
| `docs/audit/architecture-review.md`, `ui-review.md`, `layout-review.md` | Proposals |
| `docs/audit/modules/` | Half-page cards per module, reused by later runs |
| `.repo-audit/` | Scratch: scanner output, raw findings. Never committed |

`docs/audit/` reaches your main branch through the foundation pull request.

## Per-repository rules

Copy `reference/policy.md` to `docs/audit/policy.md` in a repository to change what gets fixed there or which paths are sensitive.

## Limits

- A workflow cannot ask questions mid-run. All questions come before planning and between planning and fixing.
- A run waits for a usage-limit reset at most twice, and only in an interactive terminal session or a local desktop session. After that, say "continue the audit"; finished agents are not repeated.
- The "after" scorecard is a projection: it is measured with the fix branches combined locally, before anything is merged.
- Continuing skips only work that is finished and saved on disk; an agent that was mid-way starts again.
- Planning runs the repository's own tests. Use a machine that cannot reach production data.
- The CLAUDE.md protection before the corrected file is merged is an instruction to the agents, not a hard block.
- Findings over the agent limit stay unverified and are never fixed; raise the limit or audit in parts. A critical finding needs two refuters to agree.
