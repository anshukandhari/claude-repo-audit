---
name: decide
description: Walk through the repo audit's pending decisions in dialogs. Use when the user asks "what is the audit waiting on?", "show me the audit decisions", "let me answer the audit questions", or types /repo-audit:decide.
---

# Pending decisions

1. Find the audit folder: `$(git rev-parse --show-toplevel)/.claude/worktrees/repo-audit`. If `docs/audit/DECISIONS.json` is not there, say no audit is waiting on anything and stop.
2. Read DECISIONS.json. List the unanswered items in chat as a short numbered table: kind, question, recommendation.
3. Ask them with the AskUserQuestion tool, up to 4 questions per dialog, in file order. Use each item's `options`; mark the recommendation "(Recommended)" and put it first. Kinds `architecture`, `ui` and `layout` are never approved by default: "Not now" comes first.
4. Write each answer into the item's `"answer"` field as soon as it is given, so nothing is lost if the session ends.
5. Rebuild the report: `python3 <audit folder>/.repo-audit/ref/build_report.py <audit folder>`.
6. Say what changed in two lines, and what to say next: "continue the audit" to go on with fixes, "carry out proposal <number>" for an approved architecture proposal, or "carry out the layout proposal" for an approved folder layout.

Plain words only. Never answer a decision yourself.
