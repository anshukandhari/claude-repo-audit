#!/usr/bin/env python3
"""Merge raw reviewer findings and refuter verdicts, then apply the triage rules.

Usage: merge_findings.py <audit_dir>
Reads  <audit_dir>/.repo-audit/raw/*.json        (one file per reviewer: {"findings":[...]})
       <audit_dir>/.repo-audit/verdicts/*.json   (one file per finding: {"id","verdict","severity","evidence"})
       <audit_dir>/docs/audit/map.json           (optional: {"sensitive_paths":[...]})
Writes <audit_dir>/docs/audit/findings.json, triage.json, stats.json
Deterministic: no model decides what gets fixed. The rules are the ones in reference/policy.md.
"""
import fnmatch, glob, json, os, sys

SEV = ["critical", "high", "medium", "low"]


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def main(audit_dir):
    scratch = os.path.join(audit_dir, ".repo-audit")
    out = os.path.join(audit_dir, "docs", "audit")
    os.makedirs(out, exist_ok=True)
    def norm(p):
        p = str(p).strip().replace("\\", "/")
        while p.startswith("./"):
            p = p[2:]
        return p.strip("/")

    sensitive = [norm(p) for p in load(os.path.join(out, "map.json"), {}).get("sensitive_paths", []) if norm(p)]

    def is_sensitive(path):
        path = norm(path)
        for s in sensitive:
            if any(c in s for c in "*?["):
                # a pattern: match the file, or any folder above it
                parts = path.split("/")
                if fnmatch.fnmatch(path, s) or fnmatch.fnmatch(path, s + "/*") or any(
                    fnmatch.fnmatch("/".join(parts[:i]), s.replace("**/", "*/")) or fnmatch.fnmatch("/".join(parts[:i]), s.replace("**/", ""))
                    for i in range(1, len(parts))
                ):
                    return True
            elif path == s or path.startswith(s + "/"):
                return True
        return False

    verdicts = {}
    for path in glob.glob(os.path.join(scratch, "verdicts", "*.json")):
        data = load(path, None)
        items = data if isinstance(data, list) else [data]
        for v in items:
            if isinstance(v, dict) and v.get("id"):
                verdicts.setdefault(v["id"], []).append(v)

    findings, seen, bad_files = [], set(), []
    for path in sorted(glob.glob(os.path.join(scratch, "raw", "*.json"))):
        data = load(path, None)
        if not isinstance(data, dict):
            bad_files.append(os.path.basename(path))
            continue
        for f in data.get("findings", []):
            if not isinstance(f, dict) or not f.get("id") or f["id"] in seen:
                continue
            if not f.get("file") or not f.get("scenario"):
                continue  # no location or no concrete failure scenario: discarded by rule
            seen.add(f["id"])
            sev = str(f.get("severity", "low")).lower()
            f["severity"] = sev if sev in SEV else "low"
            vs = verdicts.get(f["id"], [])
            if not vs:
                f["verdict"] = "unverified"
            elif any(v.get("verdict") == "refuted" for v in vs):
                f["verdict"] = "refuted"
            elif not all(v.get("verdict") == "confirmed" for v in vs):
                f["verdict"] = "unsure"
            elif sev == "critical" and len(vs) < 2:
                f["verdict"] = "unverified"  # a critical finding needs two refuters to agree
            else:
                f["verdict"] = "confirmed"
                # the lowest severity any refuter assigned wins
                for v in vs:
                    vsev = str(v.get("severity", "")).lower()
                    if vsev in SEV and SEV.index(vsev) > SEV.index(f["severity"]):
                        f["severity"] = vsev
            f["evidence"] = " | ".join(str(v.get("evidence", "")) for v in vs)[:1500]
            f["sensitive"] = is_sensitive(f["file"])
            findings.append(f)

    triage = []
    for f in findings:
        sev, ver = f["severity"], f["verdict"]
        if ver == "refuted":
            decision, rule = "drop", "refuted"
        elif ver == "unverified":
            decision, rule = "defer", "not verified this run (never fixed unverified)"
        elif ver == "unsure":
            decision, rule = "escalate", "refuter unsure"
        elif f.get("needs_restructure"):
            decision, rule = "proposal", "needs a restructure: goes to the architecture review"
        elif f.get("needs_taste"):
            decision, rule = "proposal", "changes look or flow: needs approval"
        elif sev in ("critical", "high"):
            decision, rule = "fix", "confirmed " + sev
        elif sev == "medium" and f["sensitive"]:
            decision, rule = "fix", "confirmed medium on a sensitive path"
        elif sev == "medium" and str(f.get("effort", "M")).upper() == "S":
            decision, rule = "fix", "confirmed medium, small"
        elif f.get("lens") == "redundancy" and f.get("kind") == "dead_code":
            decision, rule = "fix", "confirmed dead code (deletion-only pull request)"
        else:
            decision, rule = "defer", "confirmed " + sev + ", below the fix line"
        f["decision"] = decision
        triage.append({"id": f["id"], "decision": decision, "rule": rule})

    def count(key):
        c = {}
        for f in findings:
            c[f.get(key, "?")] = c.get(f.get(key, "?"), 0) + 1
        return c

    stats = {
        "total": len(findings),
        "by_verdict": count("verdict"),
        "by_decision": count("decision"),
        "by_lens": count("lens"),
        "confirmed_by_severity": {s: sum(1 for f in findings if f["verdict"] == "confirmed" and f["severity"] == s) for s in SEV},
        "unreadable_reviewer_files": bad_files,
    }
    findings.sort(key=lambda f: (SEV.index(f["severity"]), f["id"]))
    for name, data in (("findings.json", findings), ("triage.json", triage), ("stats.json", stats)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)
    print(json.dumps(stats))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
