# Audit policy

The plugin follows these rules instead of asking. To change them for one repository, copy this file to docs/audit/policy.md in that repository and edit it there.

## Done means

- No confirmed critical or high finding open
- Every fix has a test that fails without it
- Coverage on sensitive paths at least 80%, and no module below its starting point
- Every confirmed class of problem has an automatic check, or a written reason why not
- CLAUDE.md verified against the code and under 200 lines
- The scorecard is better than before

## What gets fixed (applied by scripts/merge_findings.py)

| Finding | Decision |
|---|---|
| Confirmed critical or high | fix |
| Confirmed medium on a sensitive path | fix |
| Confirmed medium, small effort | fix |
| Confirmed dead code | delete, in a deletion-only pull request |
| Needs a restructure | proposal in the architecture review; never automatic |
| Folder layout | `/repo-audit:layout`, on demand: one proposal, checked by a blind critic and a dry run; never automatic |
| Changes how the product looks or flows | proposal; never automatic |
| Refuter unsure | asked in a decision dialog |
| Refuted | dropped and remembered |
| Not verified, or anything else | queued |

Nothing unverified is ever fixed.

## Sensitive paths (pull requests labelled needs-owner; only an owner merges)

login and permissions; money (pricing, orders, invoices, payments, bank details); database migrations; CI/CD and deployment; AI prompts; .claude/, CLAUDE.md, REVIEW.md. The map step finds the real folders.

## Never automatic

Merging anything. Changing a public API, a database schema or a major library version. Rewriting git history. Running migrations or deploys. Touching a live service.

## Models (the preset is a plugin setting)

| Work | balanced | quality | economy |
|---|---|---|---|
| deep: architecture review, grouping findings, fix plans | fable | fable | opus |
| verify: refutation, fix review, reviews and fixes on sensitive paths | opus | opus | opus |
| review: lens reviewers, routine fixes | sonnet | opus | sonnet |
| mech: running tools, summarising output | haiku | haiku | haiku |

Rules that hold in every preset: the model that checks a fix is at least as strong as the one that wrote it; haiku never writes a fix.

## Review depth (the plugin setting `review_depth`)

Every depth covers every lens of every slice; the setting only changes how many reviewers share them. Sensitive slices win over busy ones. Busy = top third by recent commits.

| Slice | quick | standard (default) | deep |
|---|---|---|---|
| Sensitive | 3 reviewers: correctness; security; all other lenses | one reviewer per lens | one reviewer per lens |
| Busy | 2 reviewers: [correctness, security, prompts]; [design, redundancy, quality, ui] | 3 reviewers: correctness; security; all other lenses | one reviewer per lens |
| Other | 1 reviewer, all lenses | 2 reviewers, as for busy at quick | 2 reviewers, as for busy at quick |

Fewer reviewers means each carries more lenses, so quick can miss things deep would catch. Refutation and fix review are the same at every depth.
