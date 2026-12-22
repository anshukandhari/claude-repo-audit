---
name: status
description: Show the repo audit's progress card - which stage is running, what is done, what is left, time spent and a rough time remaining. Use when the user asks "how is the audit going?", "what stage is the audit at?", "how long will the audit take?", "audit status", or types /repo-audit:status.
---

# Audit progress

Read-only. Works while a workflow is running.

1. AUDIT is `$(git rev-parse --show-toplevel)/.claude/worktrees/repo-audit`. Run `python3 AUDIT/.repo-audit/ref/progress.py AUDIT show` and show its output exactly as printed, in a code block. Do not reword or recompute it. If AUDIT or the script does not exist, say no audit has been started here and that saying "audit this repo" starts one.
2. Under the card add at most five lines, only for what exists:
   - pull requests: `gh pr list --label audit --state all --limit 50 --json number,title,state,labels,url`: how many open, merged; which open ones need an owner
   - queued fix themes: themes in `docs/audit/themes.json` with no pull request in `prs.json`
   - decisions waiting: unanswered items in `docs/audit/DECISIONS.json`, by kind
   - if a workflow is running: `/workflows` shows each agent live
3. If the user asks where the time went or for timings, run `python3 AUDIT/.repo-audit/ref/progress.py AUDIT timings` and show its plain-text output exactly as printed, in a code block. Offer it in one line when the audit is done.
4. End with the single most useful next step, in plain words.

The time left is a rough estimate for the current stage only. Say so if the user asks for a total: later stages cannot be sized until they start.
