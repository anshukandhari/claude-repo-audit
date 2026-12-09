---
name: restructure
description: Carry out ONE approved architecture proposal from the repo audit, in small behaviour-preserving pull requests. Use when the user says "carry out proposal 2" or "do the restructure for proposal 2" after an audit, or types /repo-audit:restructure with a number. Stops unless that proposal was approved in the audit's decisions.
argument-hint: "<proposal number>"
---

# Restructure: one approved proposal

Proposal: $ARGUMENTS

AUDIT is `$(git rev-parse --show-toplevel)/.claude/worktrees/repo-audit`. Read `AUDIT/docs/audit/architecture-review.md` and `DECISIONS.json`.

## Stop unless

- The proposal's item in DECISIONS.json has the answer "Approve", given by the user. A blank answer or "Not now" is not approval: say so, offer `/repo-audit:decide`, and stop.
- The fix pull requests from the audit are merged (`gh pr list --label audit --state open` shows none besides needs-owner items the user confirms are unrelated). The tests they added are the safety net for this work.

## Rules

- One proposal per run. Behaviour must not change; a step that needs a behaviour change is written to `AUDIT/docs/audit/needs-owner.md` and not made.
- The approval lifts the "no public API or schema change" rule for this proposal only. Those pull requests are labelled needs-owner.
- Never merge, never push to the default branch, never force-push, never run migrations against a real database, never touch a live service.
- Work in a separate working copy: `git worktree add REPO/.claude/worktrees/ra-restructure-<n> -b repo-audit/restructure-<n>-step1 origin/<default>`. Never check out the default branch.
- Follow `AUDIT/docs/audit/CLAUDE.corrected.md` if the repository's CLAUDE.md has not been replaced yet. Read the module cards first.

## Steps

1. Run the full test suite on the latest default branch. If coverage of the code this proposal moves is under 80%, open one pull request that only adds tests pinning today's behaviour, then stop and ask the user to merge it first.
2. Re-read the proposal against the code as it is today. Write `AUDIT/docs/audit/restructure-<n>-plan.md`: a sequence of pull requests, each under 400 changed lines, each leaving the system working with tests passing, ordered so any step can be the last. If the proposal no longer fits the code, say so and stop.
3. Carry out the first 3 steps only, each on its own branch from the previous step. After each: full tests, linter, type checker, and a review by a separate agent (Agent tool, model opus) that sees only the diff and checks behaviour is unchanged.
4. Open the three pull requests in order, each stating which one it must be merged after, labels audit and needs-owner. Update `docs/ARCHITECTURE.md` and the module cards in the pull request where they become true.
5. Report: the pull requests in merge order, what each moves, the steps still to do, anything written to needs-owner.md. The user merges, then runs this command again for the next steps.
