#!/usr/bin/env python3
"""Progress of a repo-audit run.

  progress.py <audit_dir> stage <name> [key=value ...]   record that a stage has started
  progress.py <audit_dir> show                           print the progress card
  progress.py <audit_dir> timings                        print time per stage and the recorded totals (plain text)

The card is computed from files the run has written, so it is accurate even mid-stage.
"""
import fcntl, glob, json, os, sys
from datetime import datetime, timezone

STAGES = [
    ("questions", "Questions", "you"),
    ("ground", "Ground work: scanners, tests, CLAUDE.md check, map", "claude"),
    ("review", "Review through the lenses", "claude"),
    ("verify", "Verify: try to disprove each finding", "claude"),
    ("plan", "Triage and fix plans", "claude"),
    ("approval", "Approval", "you"),
    ("foundation", "Foundation pull request", "claude"),
    ("fix", "Fixes, test-first", "claude"),
    ("guardrails", "Guardrails pull request", "claude"),
    ("report", "Scorecard, report, tracking issue", "claude"),
    ("done", "Done", "you"),
]
ORDER = [s[0] for s in STAGES]
ALIASES = {"map": "ground"}  # "map" was merged into "ground"


def now():
    return datetime.now(timezone.utc)


def parse(ts):
    try:
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def dur(seconds):
    seconds = int(max(0, seconds))
    h, m = seconds // 3600, (seconds % 3600) // 60
    return f"{h} h {m:02d} min" if h else f"{m} min"


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def n(pattern):
    return len(glob.glob(pattern))


def progress_of(stage, d, totals):
    """Return (done, total, unit) for a stage, from files on disk. total may be None."""
    tmp, out = os.path.join(d, ".repo-audit"), os.path.join(d, "docs", "audit")
    ex = lambda *p: 1 if os.path.exists(os.path.join(*p)) else 0
    t = lambda k: int(totals[k]) if str(totals.get(k, "")).isdigit() else None
    if stage == "ground":
        cards = t("cards")
        done = ex(tmp, "scans", "summary.txt") + ex(out, "baseline.md") + ex(out, "CLAUDE.corrected.md") + ex(out, "map.json")
        done += min(n(os.path.join(out, "modules", "*.md")), cards) if cards else 0
        return done, 4 + (cards or 0), "steps"
    if stage == "review":
        return n(os.path.join(tmp, "raw", "*.json")), t("reviewers"), "reviewers"
    if stage == "verify":
        return n(os.path.join(tmp, "verdicts", "*.json")), t("refuters"), "refuters"
    if stage == "plan":
        plans = t("plans")
        done = ex(out, "findings.json") + ex(out, "themes.json") + ex(out, "report.html")
        return done + (min(n(os.path.join(out, "plans", "*.md")), plans) if plans else 0), 3 + (plans or 0), "steps"
    if stage == "approval":
        dec = load(os.path.join(out, "DECISIONS.json"), [])
        return sum(1 for x in dec if x.get("answer")), len(dec) or None, "decisions"
    if stage == "foundation":
        return ex(tmp, "done", "foundation.json"), 1, "pull request"
    if stage == "fix":
        ids = [x for x in str(totals.get("themes", "")).split(",") if x]
        return sum(ex(tmp, "done", f"{i}.json") for i in ids), len(ids) or None, "fixes"
    if stage == "guardrails":
        return ex(tmp, "done", "guardrails.json"), 1, "pull request"
    if stage == "report":
        return ex(out, "prs.json") + ex(out, "fix-report.md"), 2, "steps"
    return 0, None, ""


def set_stage(d, name, pairs):
    name = ALIASES.get(name, name)
    path = os.path.join(d, ".repo-audit", "progress.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a") as lock:  # markers may arrive close together
        fcntl.flock(lock, fcntl.LOCK_EX)
        p = load(path, {})
        ts = now().isoformat()
        p.setdefault("run_started", ts)
        stages = p.setdefault("stages", {})
        if "map" in stages:  # a card written by an older version
            stages.setdefault("ground", stages["map"])
            del stages["map"]
        if ALIASES.get(p.get("current")):
            p["current"] = ALIASES[p["current"]]
        cur = p.get("current")
        # naming an earlier stage again only adds totals: it must not move the run backwards
        back = cur in ORDER and name in ORDER and ORDER.index(name) < ORDER.index(cur) and name in stages
        if not back:
            if cur and cur != name and cur in stages and not stages[cur].get("ended"):
                stages[cur]["ended"] = ts
        st = stages.setdefault(name, {})
        st.setdefault("started", ts)  # a relaunch keeps the first start time
        if not back:
            st["ended"] = ts if name == "done" else None
            p["current"] = name
        if pairs:
            st.setdefault("totals", {}).update(pairs)
        tmpfile = path + ".tmp"
        with open(tmpfile, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=1)
        os.replace(tmpfile, path)
    print(f"stage: {name}")


def timings(d):
    p = load(os.path.join(d, ".repo-audit", "progress.json"), None)
    if not p:
        print("No audit run has been started in this repository.")
        return
    stages, cur, t = p.get("stages", {}), ALIASES.get(p.get("current"), p.get("current")), now()
    stages = dict(stages)
    if "map" in stages:
        stages.setdefault("ground", stages["map"])

    def fmt(sec):
        sec = int(max(0, sec))
        return f"{sec // 3600} h {sec % 3600 // 60:02d} min {sec % 60:02d} s" if sec >= 3600 else f"{sec // 60} min {sec % 60:02d} s"

    t0 = parse(p.get("run_started", ""))
    lines = ["REPO AUDIT TIMINGS", "=================="]
    for key, label, who in STAGES:
        st = stages.get(key)
        if not st or key == "done":
            continue
        a, b = parse(st.get("started") or ""), parse(st.get("ended") or "")
        running = b is None and key == cur
        if a and (b or running):
            took = fmt(((b or t) - a).total_seconds()) + (" (running)" if running else "")
        else:
            took = "not finished"
        totals = ", ".join(f"{k}={v}" for k, v in sorted((st.get("totals") or {}).items()))
        lines.append(f"{key:<11} {took:<24} {totals}")
    if t0:
        end = parse(stages.get("done", {}).get("ended") or "") or t
        lines.append(f"{'total':<11} {fmt((end - t0).total_seconds())}" + ("" if cur == "done" else " (so far)"))
    print("\n".join(lines))


def show(d):
    p = load(os.path.join(d, ".repo-audit", "progress.json"), None)
    if not p:
        print("No audit run has been started in this repository. Say \"audit this repo\" to start one.")
        return
    stages, cur = dict(p.get("stages", {})), p.get("current", "")
    cur = ALIASES.get(cur, cur)
    if "map" in stages:
        stages.setdefault("ground", stages["map"])
    t0, t = parse(p.get("run_started", "")), now()
    ci = ORDER.index(cur) if cur in ORDER else -1
    lines = []
    for i, (key, label, who) in enumerate(STAGES):
        st = stages.get(key, {})
        a, b = parse(st.get("started") or ""), parse(st.get("ended") or "")
        if key == "done":
            lines.append(f"  {'[x]' if cur == 'done' else '[ ]'} {label}")
            continue
        if i < ci or (st.get("ended") and key != cur):
            took = f"  ({dur((b - a).total_seconds())})" if a and b else ""
            lines.append(f"  [x] {label}{took}" if a else f"  [-] {label}  (skipped)")
        elif key == cur:
            done, total, unit = progress_of(key, d, st.get("totals", {}))
            spent = (t - a).total_seconds() if a else 0
            lines.append(f"  [>] {label}   <-- now{'  (waiting for you)' if who == 'you' else ''}")
            if total:
                done = min(done, total)
                width = 24
                fill = int(width * done / total)
                lines.append(f"        [{'#' * fill}{'.' * (width - fill)}] {done} of {total} {unit} ({int(100 * done / total)}%)")
            detail = f"        {dur(spent)} in this stage"
            if who == "claude" and total and 0 < done < total and unit in ("reviewers", "refuters", "fixes"):
                detail += f"; about {dur(spent / done * (total - done))} left in it (rough: assumes the same pace, and a usage-limit pause adds waiting time)"
            elif who == "claude":
                detail += "; too early to estimate what is left"
            lines.append(detail)
        else:
            lines.append(f"  [ ] {label}")
    head = "REPO AUDIT PROGRESS"
    spent_all = f"Time since start: {dur((t - t0).total_seconds())}" if t0 else ""
    after = "Stages not yet started cannot be estimated: their size is only known once the stage before them finishes."
    print("\n".join([head, "=" * len(head), spent_all, ""] + lines + ["", after]))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[2] == "stage":
        set_stage(sys.argv[1], sys.argv[3], dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a))
    elif len(sys.argv) == 3 and sys.argv[2] == "show":
        show(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[2] == "timings":
        timings(sys.argv[1])
    else:
        sys.exit(__doc__)
