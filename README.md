# claude-repo-audit

A private Claude Code plugin marketplace. It holds one plugin, **repo-audit**: audit a whole repository, plan the fixes, then fix them test-first and open pull requests.

## Install it (once, by an admin)

1. This repository, `anshukandhari/claude-repo-audit`, is private: give each person or machine that installs the plugin read access to it.
2. Add it to your Claude Code managed settings, next to the plugins you already enable there:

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

Every machine that reads the managed settings, dev servers included, then has the plugin. Each machine needs git access to the private repository (an SSH key or an HTTPS login that can read it).

To try it on one machine first, inside Claude Code:

```
/plugin marketplace add anshukandhari/claude-repo-audit
/plugin install repo-audit@claude-repo-audit
```

## Use it

In the repository you want audited, open Claude Code and say **"audit this repo"**. Keep Claude Code open while it works (on a server, tmux keeps the session alive if your connection drops). Ask "how is the audit going?" at any time.

| Command | What it does |
|---|---|
| `/repo-audit:run` or "audit this repo" | The whole thing: a few questions, planning, one approval, fixing, report. "Continue the audit" picks up an interrupted run or the queued fixes, without re-auditing. |
| `/repo-audit:decide` | Walk through anything still waiting for a decision, in dialogs. |
| `/repo-audit:status` or "how is the audit going?" | The progress card: stages, the current one, how much is done, time spent, rough time left. |
| `/repo-audit:restructure <n>` | Carry out one architecture proposal you approved. |

It needs: git, the `gh` command signed in with permission to push branches and open pull requests, Python 3, and Claude Code 2.1.319 or later with dynamic workflows on. To walk away from a run, use auto mode and approve the short command list the plugin offers at the start; otherwise agents may stop and wait for permission.

See `plugins/repo-audit/README.md` for how it works, the settings and the model guide.
