# claude-repo-audit

A Claude Code plugin marketplace. It holds one plugin, **repo-audit**: audit a whole repository, plan the fixes, then fix them test-first and open pull requests.

## Install it (once, by an admin)

1. Add it to your Claude Code managed settings, next to the plugins you already enable there:

```json
{
  "extraKnownMarketplaces": {
    "claude-repo-audit": { "source": { "source": "github", "repo": "anshukandhari/claude-repo-audit" } }
  },
  "enabledPlugins": {
    "repo-audit@claude-repo-audit": true
  }
}
```

Every machine that reads the managed settings, dev servers included, then has the plugin. The repository is public, so no extra access setup is needed.

To try it on one machine first, inside Claude Code:

```
/plugin marketplace add anshukandhari/claude-repo-audit
/plugin install repo-audit@claude-repo-audit
```

## Guides

- **[Team Guide](https://anshukandhari.github.io/claude-repo-audit/)**: a short, plain-language walkthrough for people using the plugin.
- **[Admin Guide](https://anshukandhari.github.io/claude-repo-audit/admin-guide.html)**: install, how it works (with diagrams), models, settings and a glossary.

## Use it

In the repository you want audited, open Claude Code and say **"audit this repo"**. Keep Claude Code open while it works (on a server, tmux keeps the session alive if your connection drops). Ask "how is the audit going?" at any time.

| Command | What it does |
|---|---|
| `/repo-audit:run` or "audit this repo" | The whole thing: a few questions, planning, one approval, fixing, report. "Continue the audit" picks up an interrupted run or the queued fixes, without re-auditing. |
| `/repo-audit:decide` | Walk through anything still waiting for a decision, in dialogs. |
| `/repo-audit:status` or "how is the audit going?" | The progress card: stages, the current one, how much is done, time spent, rough time left. |
| `/repo-audit:restructure <n>` | Carry out one architecture proposal you approved. |
| `/repo-audit:layout` or "review the folder layout" | Check the folder structure against the stack's own conventions; proposes a target layout only where it pays, checked by a second agent and a dry run. Changes nothing. |
| `/repo-audit:restructure L` | Carry out the folder layout you approved, in small pull requests. |

It needs: git, the `gh` command signed in with permission to push branches and open pull requests, Python 3, and Claude Code 2.1.334 or later with dynamic workflows on. To walk away from a run, use auto mode and approve the short command list the plugin offers at the start; otherwise agents may stop and wait for permission.

The plugin has a **Review depth** setting (`quick`, `standard` default, `deep`). On a machine with few CPUs, Claude Code allows fewer than 16 agents at once; to allow more, put `{ "env": { "CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS": "32" } }` in the managed settings. After the pull requests open, `/steward` (typed by you) can keep one green, `/schedule` can repeat the audit, and `/fast` is faster but costs extra usage credits. No speed-up is claimed: it is unmeasured on a real repository.

See `plugins/repo-audit/README.md` for how it works, the settings and the model guide.
