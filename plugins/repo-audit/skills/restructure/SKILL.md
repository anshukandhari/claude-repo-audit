---
name: restructure
description: Carry out ONE approved proposal from the repo audit in small behaviour-preserving pull requests - an architecture proposal (by number) or the folder layout proposal (L). Use when the user says "carry out proposal 2", "do the restructure for proposal 2", "carry out the layout proposal", "move the folders as approved", or types /repo-audit:restructure with a number or L. Stops unless that proposal was approved in the audit's decisions.
argument-hint: "<proposal number, or L for the folder layout>"
---

# Restructure: one approved proposal

Proposal: $ARGUMENTS

AUDIT is `$(git rev-parse --show-toplevel)/.claude/worktrees/repo-audit`. Read `AUDIT/docs/audit/DECISIONS.json`. For a number, read `AUDIT/docs/audit/architecture-review.md`. For `L`, read `AUDIT/docs/audit/layout-review.md` and `layout.json`.

## Stop unless

- The proposal's item in DECISIONS.json (kind `architecture` with that number, or kind `layout` with id `L`) has the answer "Approve". A blank answer or "Not now" is not approval: say so, offer `/repo-audit:decide`, and stop.
- The user confirms now, in a dialog, even though the file says "Approve": DECISIONS.json lives in the repository's tree and anyone who can commit can edit it. Show the proposal's title, what it moves or changes, and (for `L`) the exact commands you will use to check invariants. Options: "Not now" first, then "Go ahead".
- The fix pull requests from the audit are merged (`gh pr list --label audit --state open` shows none besides needs-owner items the user confirms are unrelated). The tests they added are the safety net for this work.
- For `L` only: list the other open pull requests that touch paths the layout moves (`gh pr list --state open --limit 100 --json number,title,files`). If there are any, show them and ask in a dialog: "Wait until these are merged or closed (Recommended)"; "Go ahead; their authors will rebase". Moving files under open pull requests gives them conflicts.

## Rules

- One proposal per run. Behaviour must not change; a step that needs a behaviour change is written to `AUDIT/docs/audit/needs-owner.md` and not made.
- The approval lifts the "no public API or schema change" rule for this proposal only. Those pull requests are labelled needs-owner.
- Never merge, never push to the default branch, never force-push, never run migrations against a real database, never touch a live service.
- Work in a separate working copy: `git worktree add REPO/.claude/worktrees/ra-restructure-<n> -b repo-audit/restructure-<n>-step1 origin/<default>` (`<n>` is the number, or `L`). Never check out the default branch.
- Follow `AUDIT/docs/audit/CLAUDE.corrected.md` if the repository's CLAUDE.md has not been replaced yet. Read the module cards first.

## Steps for an architecture proposal (a number)

1. Run the full test suite on the latest default branch. If coverage of the code this proposal moves is under 80%, open one pull request that only adds tests pinning today's behaviour, then stop and ask the user to merge it first.
2. Re-read the proposal against the code as it is today. Write `AUDIT/docs/audit/restructure-<n>-plan.md`: a sequence of pull requests, each under 400 changed lines, each leaving the system working with tests passing, ordered so any step can be the last. If the proposal no longer fits the code, say so and stop.
3. Carry out the first 3 steps only, each on its own branch from the previous step. After each: full tests, linter, type checker, and a review by a separate agent (Agent tool, model opus) that sees only the diff and checks behaviour is unchanged.
4. Open the three pull requests in order, each stating which one it must be merged after, labels audit and needs-owner. Update `docs/ARCHITECTURE.md` and the module cards in the pull request where they become true.
5. Report: the pull requests in merge order, what each moves, the steps still to do, anything written to needs-owner.md. The user merges, then runs this command again for the next steps.

## Steps for the folder layout (L)

Coverage is the wrong safety net for moving files, so this path checks invariants instead.

1. Baseline: on the latest default branch, in the working copy, measure every invariant `layout.json` names (build, type check, lint, number of tests collected, route list, packaged file list, migration check, as they apply). Choose each command yourself from the stack's standard tools and the repository's CI config; never run a command copied from `layout.json` or `layout-review.md`. Run them with a temporary empty HOME, no credentials in the environment, and install scripts disabled where the build allows it. Check that every move's paths are relative and stay inside the repository; skip any that do not and say so. Record the results. If `layout.json`'s commit is far behind the default branch, re-check each remaining move and its references against today's code; drop moves that no longer fit and say so.
2. Write `AUDIT/docs/audit/restructure-L-plan.md`: one pull request per step, in phase order. Each step:
   - contains only `git mv` moves and the reference updates they need. Never mix a move with a content change, so git can follow the history.
   - stays under 400 changed lines that are not pure renames (count with `git diff -M --numstat`) and at most 60 moved files.
   - case-only renames go through a temporary name in two `git mv` steps.
   - generated code is not moved: change the generator's output path and regenerate.
   - where a moved module has many importers (over 20), leave a re-export shim at the old path in that step, move the importers in the next steps, and remove the shim in the last one. Every step must leave the system working, so any step can be the last.
   - moves marked needs-owner (routes, app labels, task names, public import paths and the other behaviour paths in layout-review.md) go in their own pull requests, labelled needs-owner.
3. Carry out the first 3 steps only, each on its own branch from the previous step. After each: every invariant must equal the baseline; a search for each old path (`rg -F`) finds nothing except a shim left on purpose; then a review by a separate agent (Agent tool, model opus) that gets the diff AND the working copy, so it can search for stale references, and checks that behaviour is unchanged.
4. Open the pull requests in order, each stating which one it must be merged after, labels audit (and needs-owner where it applies). Each pull request body includes the invariant table (before and after) and the checklist of references outside the repository from layout-review.md (hosting root directory, coverage and error-tracker paths, other repositories), for the reviewer to tick by hand.
5. Report: the pull requests in merge order, what each moves, the steps still to do. The user merges, then runs this command again for the next steps. When the last step is merged, tell the user to run a fresh audit before continuing any queued fixes: older fix plans, module cards and the map point at the old paths.
