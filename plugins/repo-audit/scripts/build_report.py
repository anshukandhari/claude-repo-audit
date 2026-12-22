#!/usr/bin/env python3
"""Build docs/audit/report.html from the audit's JSON files. Usage: build_report.py <audit_dir>
One self-contained HTML file, no external resources. Missing inputs are shown as "not available".
Also writes docs/audit/findings.md (when findings.json exists) and docs/audit/DECISIONS.md (when DECISIONS.json exists)."""
import html, json, os, sys


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def e(x):
    return html.escape("" if x is None else str(x))


SEV = ["critical", "high", "medium", "low"]


def where(f):
    return f"{f.get('file') or '?'}{':' + str(f.get('line')) if f.get('line') else ''}"


def one_line(x):
    return " ".join(str(x or "").split())


def write_findings_md(out, findings, decisions):
    findings = [f for f in findings if isinstance(f, dict)]
    sev = lambda f: SEV.index(f.get("severity")) if f.get("severity") in SEV else len(SEV)
    asked = set()
    for d in decisions if isinstance(decisions, list) else []:
        if isinstance(d, dict):
            asked.update(d.get("findingIds") or [])
    by_sev, by_ver = {}, {}
    for f in findings:
        by_sev[f.get("severity", "?")] = by_sev.get(f.get("severity", "?"), 0) + 1
        by_ver[f.get("verdict", "?")] = by_ver.get(f.get("verdict", "?"), 0) + 1
    lines = ["# Findings", "", f"{len(findings)} findings were raised and merged.", "", "## Counts", "",
             "By severity: " + (", ".join(f"{k} {by_sev[k]}" for k in SEV if k in by_sev) or "none"),
             "", "By verdict: " + (", ".join(f"{k} {v}" for k, v in sorted(by_ver.items())) or "none"), ""]
    confirmed = sorted((f for f in findings if f.get("verdict") == "confirmed"), key=lambda f: (sev(f), str(f.get("id"))))
    lines += ["## Confirmed findings", ""]
    if not confirmed:
        lines += ["None.", ""]
    for f in confirmed:
        lines.append(f"- **{f.get('severity', '?')}** `{where(f)}` ({f.get('id')}, {f.get('lens', '')}): {one_line(f.get('claim') or f.get('class'))}")
        if f.get("scenario"):
            lines.append(f"  - What goes wrong: {one_line(f.get('scenario'))}")
        if f.get("fix"):
            lines.append(f"  - Suggested fix: {one_line(f.get('fix'))}")
        if f.get("decision"):
            lines.append(f"  - What happens next: {f.get('decision')}")
    unsure = sorted((f for f in findings if f.get("decision") == "escalate" and f.get("id") not in asked), key=lambda f: (sev(f), str(f.get("id"))))
    lines += ["", "## Unsure, not yet asked", ""]
    if not unsure:
        lines += ["None.", ""]
    for f in unsure:
        lines.append(f"- **{f.get('severity', '?')}** `{where(f)}` ({f.get('id')}): {one_line(f.get('claim') or f.get('class'))}")
        if f.get("evidence"):
            lines.append(f"  - Refuter's note: {one_line(f.get('evidence'))[:400]}")
    refuted = [f for f in findings if f.get("verdict") == "refuted"]
    lines += ["", "## Refuted", ""]
    if not refuted:
        lines += ["None.", ""]
    for f in sorted(refuted, key=lambda f: (sev(f), str(f.get("id")))):
        lines.append(f"- `{where(f)}` ({f.get('id')}): {one_line(f.get('claim') or f.get('class'))[:160]}. Why not: {one_line(f.get('evidence'))[:300] or 'no reason recorded'}")
    with open(os.path.join(out, "findings.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def write_decisions_md(out, decisions):
    lines = ["# Decisions", "", "Things only a person can decide. Recommended answers are marked.", ""]
    items = [d for d in decisions if isinstance(d, dict)] if isinstance(decisions, list) else []
    if not items:
        lines.append("Nothing is waiting for a decision.")
    for d in items:
        lines.append(f"## {d.get('id', '')} ({d.get('kind', '')}): {one_line(d.get('question'))}")
        lines.append("")
        if d.get("detail"):
            lines += [str(d["detail"]).strip(), ""]
        for o in d.get("options") or []:
            lines.append(f"- {o}{'  (recommended)' if o == d.get('recommendation') else ''}")
        if d.get("findingIds"):
            lines.append(f"- Findings: {', '.join(str(i) for i in d['findingIds'])}")
        lines.append(f"- Answer: {d.get('answer') if d.get('answer') else 'not answered yet'}")
        lines.append("")
    with open(os.path.join(out, "DECISIONS.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main(audit_dir):
    out = os.path.join(audit_dir, "docs", "audit")
    stats = load(os.path.join(out, "stats.json"), {})
    findings = load(os.path.join(out, "findings.json"), [])
    themes = load(os.path.join(out, "themes.json"), [])
    now = load(os.path.join(out, "metrics.json"), {})
    before = load(os.path.join(out, "metrics.before.json"), {})
    decisions = load(os.path.join(out, "DECISIONS.json"), [])
    prs = load(os.path.join(out, "prs.json"), {})

    sev = stats.get("confirmed_by_severity", {})
    tiles = "".join(
        f'<div class="tile {k}"><b>{e(sev.get(k, 0))}</b><span>{k}</span></div>' for k in ("critical", "high", "medium", "low")
    )
    bv = stats.get("by_verdict", {})
    bd = stats.get("by_decision", {})
    funnel = (
        f'<p class="m">{e(stats.get("total", 0))} raised by reviewers &rarr; {e(bv.get("confirmed", 0))} confirmed, '
        f'{e(bv.get("refuted", 0))} refuted, {e(bv.get("unsure", 0))} unsure, {e(bv.get("unverified", 0))} not verified this run</p>'
        f'<p class="m">Of the confirmed: {e(bd.get("fix", 0))} to fix, {e(bd.get("proposal", 0))} proposals needing approval, {e(bd.get("defer", 0))} queued. '
        f'{e(bd.get("escalate", 0))} unsure findings are waiting to be asked about.</p>'
    )

    rows = []
    mb, mn = before.get("metrics", {}), now.get("metrics", {})
    same = before.get("date") == now.get("date") and before.get("commit") == now.get("commit")
    for k in sorted(set(mb) | set(mn)):
        b, n = mb.get(k), mn.get(k)
        delta = ""
        if not same and isinstance(b, (int, float)) and isinstance(n, (int, float)) and b != n:
            delta = f"{n - b:+g}"
        rows.append(f"<tr><td>{e(k)}</td><td>{e('n/a' if b is None else b)}</td><td>{e('n/a' if n is None else n)}</td><td>{e(delta)}</td></tr>")
    score = (
        "<table><thead><tr><th>Measure</th><th>Before (" + e(before.get("date", "?")) + ")</th><th>" + ("After, projected" if now.get("projected") else "Now") + " (" + e(now.get("date", "?")) + ")</th><th>Change</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table>"
    ) if rows else '<p class="m">Scorecard not available.</p>'
    if now.get("projected") and rows:
        score += '<p class="m">Projected: measured with this run\'s fix branches combined locally. The pull requests are not merged yet, so the main branch still shows the "before" numbers.</p>'
    if same and rows:
        score += '<p class="m">Before and now are the same measurement: no fixes have been measured yet.</p>'

    pr_rows = []
    for key, label in (("foundation", "Foundation: CLAUDE.md, architecture notes, audit notes"), ("guardrails", "Guardrails: automatic checks")):
        p = prs.get(key) or {}
        if p:
            pr_rows.append(f"<tr><td>{e(label)}</td><td>{e(p.get('pr') or p.get('note') or '')}</td><td>needs owner</td></tr>")
    for t in prs.get("themes", []):
        state = "opened" if t.get("ok") else "not fixed"
        pr_rows.append(f"<tr><td>{e(t.get('id'))} &middot; {e(t.get('title'))}</td><td>{e(t.get('pr') or t.get('note') or '')}</td><td>{state}{' &middot; needs owner' if t.get('sensitive') else ''}</td></tr>")
    pr_html = ("<table><thead><tr><th>Pull request</th><th>Link or reason</th><th>State</th></tr></thead><tbody>" + "".join(pr_rows) + "</tbody></table>") if pr_rows else '<p class="m">No pull requests yet: this is the planning report.</p>'

    done_ids = {t.get("id") for t in prs.get("themes", []) if t.get("ok")}
    th_rows = "".join(
        f"<tr><td>{e(t.get('id'))}</td><td>{e(t.get('title'))}</td><td>{e(t.get('severity'))}</td><td>{len(t.get('findingIds', []))}</td>"
        f"<td>{'pull request opened' if t.get('id') in done_ids else 'queued'}{' &middot; needs owner' if t.get('sensitive') else ''}</td></tr>"
        for t in themes
    )
    th_html = ("<table><thead><tr><th>Theme</th><th>What</th><th>Severity</th><th>Findings</th><th>State</th></tr></thead><tbody>" + th_rows + "</tbody></table>") if th_rows else '<p class="m">No fix themes.</p>'

    open_dec = [d for d in decisions if not d.get("answer")]
    dec_html = "".join(f"<li><b>{e(d.get('kind'))}</b>: {e(d.get('question'))} <span class='m'>Recommended: {e(d.get('recommendation'))}</span></li>" for d in open_dec)
    dec_html = f"<ul>{dec_html}</ul>" if dec_html else '<p class="m">Nothing is waiting for a decision.</p>'

    worst = [f for f in findings if f.get("verdict") == "confirmed"][:40]
    f_rows = "".join(
        f"<tr><td><span class='pill {e(f.get('severity'))}'>{e(f.get('severity'))}</span></td><td>{e(f.get('lens'))}</td>"
        f"<td><code>{e(f.get('file'))}{':' + e(f.get('line')) if f.get('line') else ''}</code></td><td>{e(f.get('scenario'))}</td><td>{e(f.get('decision'))}</td></tr>"
        for f in worst
    )
    f_html = ("<table><thead><tr><th>Severity</th><th>Lens</th><th>Where</th><th>What goes wrong</th><th>Decision</th></tr></thead><tbody>" + f_rows + "</tbody></table>") if f_rows else '<p class="m">No confirmed findings.</p>'

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Repo audit report {e(now.get('date', ''))}</title><style>
:root{{--bg:#f4f6f8;--p:#fff;--ink:#16222e;--m:#5b6b7a;--l:#cfd8e1;--c:#b3362b;--h:#b45f06;--md:#1f5fa8;--lo:#5b6b7a}}
@media (prefers-color-scheme:dark){{:root{{--bg:#10171f;--p:#18222d;--ink:#e6edf3;--m:#93a3b3;--l:#2f3d4b;--c:#f08478;--h:#f0a94a;--md:#7db4f0;--lo:#93a3b3}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}}main{{max-width:1040px;margin:0 auto;padding:24px 16px 60px}}
h1{{margin:0 0 4px}}h2{{margin:32px 0 10px;font-size:1.2rem}}.m{{color:var(--m);font-size:.9rem}}
.tiles{{display:flex;gap:10px;flex-wrap:wrap}}.tile{{background:var(--p);border:1px solid var(--l);border-top:4px solid var(--lo);border-radius:8px;padding:10px 18px;min-width:110px}}
.tile b{{display:block;font-size:1.8rem}}.tile.critical{{border-top-color:var(--c)}}.tile.high{{border-top-color:var(--h)}}.tile.medium{{border-top-color:var(--md)}}
.w{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;background:var(--p);border:1px solid var(--l);font-size:.9rem}}
th,td{{text-align:left;padding:7px 10px;border-top:1px solid var(--l);vertical-align:top}}th{{color:var(--m);font-size:.78rem;text-transform:uppercase}}
code{{font-size:.82rem;word-break:break-all}}.pill{{padding:1px 8px;border-radius:99px;border:1px solid var(--lo);font-size:.78rem}}
.pill.critical{{border-color:var(--c);color:var(--c)}}.pill.high{{border-color:var(--h);color:var(--h)}}.pill.medium{{border-color:var(--md);color:var(--md)}}
</style></head><body><main>
<h1>Repo audit report</h1><p class="m">{e(now.get('date', ''))} &middot; commit {e(now.get('commit', ''))} &middot; built by the repo-audit plugin</p>
<h2>Confirmed findings</h2><div class="tiles">{tiles}</div>{funnel}
<h2>Scorecard</h2><div class="w">{score}</div>
<h2>Pull requests</h2><div class="w">{pr_html}</div>
<h2>Fix themes</h2><div class="w">{th_html}</div>
<h2>Waiting for a decision</h2>{dec_html}
<h2>Worst confirmed findings</h2><div class="w">{f_html}</div>
<p class="m">Full detail: findings.md, architecture-review.md, layout-review.md (if a folder layout review was run), config-review.md and the plans/ folder beside this file.</p>
</main></body></html>"""
    if os.path.exists(os.path.join(out, "findings.json")) and isinstance(findings, list):
        write_findings_md(out, findings, decisions)
    if os.path.exists(os.path.join(out, "DECISIONS.json")):
        write_decisions_md(out, decisions)
    with open(os.path.join(out, "report.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    print("report written:", os.path.join(out, "report.html"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
