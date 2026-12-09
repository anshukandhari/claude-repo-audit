# Review instructions

These rules apply to every code review in this repository: `/code-review`,
ultrareview, Claude Code Review on pull requests, and the monthly audit.
Project context lives in CLAUDE.md; this file only says what to flag and how hard.

## What Important means here

Reserve Important for findings that would:
- produce a wrong amount, quantity, tax, price or status on any money or order
  document (quotes, purchase orders, invoices, payments, credit notes)
- let one user, vendor or customer read or change another's data
- leak secrets, credentials, bank details or personal data (logs, errors, API responses, prompts)
- break a deployment, a migration or a rollback
- let user-supplied text reach an LLM system prompt, a shell, SQL or HTML without escaping

Style, naming and refactoring suggestions are Nit at most.

## Cap the nits

Report at most five Nits per review.

## Evidence rule

Every claim about behaviour needs a `file:line` citation from the source.
Do not infer behaviour from a function or variable name alone.

## Do not report

- Anything CI already enforces: formatting, lint, type errors
- Generated files, lockfiles, vendored code, minified bundles
- Test-only code that intentionally breaks production rules
- TODO: add paths, e.g. `migrations/archive/`, `scripts/one-off/`

## Always check

- Money is never stored or calculated in floating point
- Every database query that returns business data is scoped to the caller's permissions
- New API routes have authentication, authorisation and at least one test
- New or changed LLM prompts: user input is clearly separated from instructions,
  model output is validated before use, no secrets in the prompt text
- Database migrations are backward compatible and reversible
- No new dependency without a stated reason in the PR description
- Code is not duplicated from elsewhere in the repo; reuse the existing helper
- TODO: add your own rules (one line each)

## Higher bar areas

In `scripts/` and `notebooks/`: only report if near-certain and severe.
TODO: edit or delete this section.
