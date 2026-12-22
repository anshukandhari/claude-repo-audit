#!/usr/bin/env python3
"""Split scanner results per slice, so each reviewer reads only the findings for its own files.

Usage: slice_scans.py <audit_dir>
Reads  .repo-audit/slices.json                 ([{"id","files":[...]}])
       .repo-audit/scans/                      (semgrep, trivy, osv, gitleaks, jscpd, checkov, actionlint, zizmor, lizard)
Writes .repo-audit/scans/by-slice/<id>.json    ({"slice":id,"findings":[{"tool","file","line","rule","severity","message"}]})
Prints {"slices":N,"entries":M}.
Missing or broken scanner files are skipped. A secret value is never copied: gitleaks entries carry rule and location only.
"""
import csv, json, os, sys

SEV_ORDER = ["critical", "high", "medium", "low", "info"]
MAX_MSG = 300
LIZARD_CCN = 15  # same threshold the scorecard uses


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def sev(value):
    s = str(value or "").strip().lower()
    return {"error": "high", "warning": "medium", "warn": "medium", "moderate": "medium", "informational": "info",
            "note": "info", "unknown": "info", "negligible": "info", "": "info"}.get(s, s if s in SEV_ORDER else "info")


def cvss_sev(score):
    try:
        x = float(score)
    except (TypeError, ValueError):
        return None
    return "critical" if x >= 9 else "high" if x >= 7 else "medium" if x >= 4 else "low"


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def msg(*parts):
    return " ".join(str(p) for p in parts if p).replace("\n", " ")[:MAX_MSG]


def dicts(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def get(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def semgrep(data):
    for r in dicts(get(data, "results")):
        yield "semgrep", r.get("path"), get(r, "start", "line"), r.get("check_id"), sev(get(r, "extra", "severity")), msg(get(r, "extra", "message"))


def trivy(data):
    for res in dicts(get(data, "Results")):
        target = res.get("Target")
        for v in dicts(res.get("Vulnerabilities")):
            yield "trivy", target, None, v.get("VulnerabilityID"), sev(v.get("Severity")), msg(v.get("PkgName"), v.get("InstalledVersion"), "-", v.get("Title"))
        for m in dicts(res.get("Misconfigurations")):
            yield "trivy", target, get(m, "CauseMetadata", "StartLine"), m.get("ID"), sev(m.get("Severity")), msg(m.get("Title"), m.get("Message"))
        for s in dicts(res.get("Secrets")):  # rule and location only: never Match or Code
            yield "trivy", target, s.get("StartLine"), s.get("RuleID"), sev(s.get("Severity")), msg(s.get("Title"))
        for lic in dicts(res.get("Licenses")):
            yield "trivy", lic.get("FilePath") or target, None, "license:" + str(lic.get("Name") or lic.get("PkgName") or ""), sev(lic.get("Severity")), msg(lic.get("PkgName"), lic.get("Name"))


def osv(data):
    for res in dicts(get(data, "results")):
        path = get(res, "source", "path")
        for pk in dicts(res.get("packages")):
            pkg = pk.get("package") or {}
            scores = {}
            for g in dicts(pk.get("groups")):
                for i in g.get("ids") or []:
                    scores[i] = g.get("max_severity")
            for v in dicts(pk.get("vulnerabilities")):
                s = cvss_sev(scores.get(v.get("id"))) or sev(get(v, "database_specific", "severity"))
                yield "osv-scanner", path, None, v.get("id"), s, msg(pkg.get("name"), pkg.get("version"), "-", v.get("summary"))


def gitleaks(data):
    for r in dicts(data):  # rule and location only: never Secret, Match or Description text
        yield "gitleaks", r.get("File"), r.get("StartLine"), r.get("RuleID"), "high", "possible secret found by this rule"


def jscpd(data):
    for d in dicts(get(data, "duplicates")):
        a, b = d.get("firstFile") or {}, d.get("secondFile") or {}
        for me, other in ((a, b), (b, a)):
            yield "jscpd", me.get("name"), me.get("start"), "duplicate-code", "low", \
                msg(f"{d.get('lines')} duplicated lines, also in {other.get('name')}:{other.get('start')}-{other.get('end')}")


def checkov(data):
    blocks = data if isinstance(data, list) else [data]
    for blk in dicts(blocks):
        for c in dicts(get(blk, "results", "failed_checks")):
            rng = c.get("file_line_range")
            yield "checkov", c.get("file_path"), rng[0] if isinstance(rng, list) and rng else None, c.get("check_id"), sev(c.get("severity") or "medium"), msg(c.get("check_name"), c.get("resource"))


def zizmor(data):
    for r in dicts(data):
        s = sev(get(r, "determinations", "severity"))
        for loc in dicts(r.get("locations")):
            key = get(loc, "symbolic", "key") or {}
            local = key.get("Local") if isinstance(key, dict) else None
            path = (local or {}).get("given_path") or get(loc, "symbolic", "given_path") or loc.get("path")
            row = get(loc, "concrete", "location", "start_point", "row")
            yield "zizmor", path, row + 1 if isinstance(row, int) else None, r.get("ident"), s, msg(r.get("desc"))
            break  # the first location is the primary one


def actionlint(text):
    import re
    for line in text.splitlines():
        m = re.match(r"^(.+?):(\d+):\d+: (.*?)(?: \[([\w-]+)\])?$", line)
        if m:
            yield "actionlint", m.group(1), int(m.group(2)), m.group(4) or "actionlint", "medium", msg(m.group(3))


def lizard(text):
    for row in csv.reader(text.splitlines()):
        if len(row) < 8:
            continue
        ccn = as_int(row[1])
        if ccn is None or ccn <= LIZARD_CCN:
            continue
        yield "lizard", row[6], as_int(row[9]) if len(row) > 9 else None, "complexity", "low", msg(f"cyclomatic complexity {ccn} in {row[7]}")


class Paths:
    def __init__(self, audit_dir):
        self.roots = []
        for r in (os.path.abspath(audit_dir), os.path.realpath(audit_dir)):
            if r not in self.roots:
                self.roots.append(r)

    def norm(self, p):
        if not p or not isinstance(p, str):
            return None
        p = p.strip().replace("\\", "/")
        for r in self.roots:
            r = r.replace("\\", "/").rstrip("/") + "/"
            if p.startswith(r):
                p = p[len(r):]
                break
        while p.startswith("./"):
            p = p[2:]
        return p.lstrip("/") or None


def collect(audit_dir):
    scans = os.path.join(audit_dir, ".repo-audit", "scans")
    sources = [
        (semgrep, load_json, "semgrep.json"), (trivy, load_json, "trivy.json"), (osv, load_json, "osv.json"),
        (gitleaks, load_json, "gitleaks.json"), (jscpd, load_json, os.path.join("jscpd", "jscpd-report.json")),
        (checkov, load_json, "checkov.json"), (zizmor, load_json, "zizmor.json"),
        (actionlint, lambda p: read_text(p), "actionlint.txt"), (lizard, lambda p: read_text(p), "lizard.csv"),
    ]
    paths, out = Paths(audit_dir), []
    for fn, loader, name in sources:
        path = os.path.join(scans, name)
        if not os.path.isfile(path):
            continue
        data = loader(path)
        if data is None:
            continue
        try:
            for tool, file, line, rule, s, message in fn(data):
                f = paths.norm(file)
                if f:
                    out.append({"tool": tool, "file": f, "line": as_int(line), "rule": str(rule or ""), "severity": s, "message": message})
        except Exception as exc:  # a scanner with an unexpected shape must not stop the others
            sys.stderr.write(f"slice_scans: could not read {name}: {exc}\n")
    out.sort(key=lambda e: (SEV_ORDER.index(e["severity"]), e["file"], e["line"] or 0))
    return out


def main(audit_dir):
    tmp = os.path.join(audit_dir, ".repo-audit")
    slices = load_json(os.path.join(tmp, "slices.json"))
    slices = [s for s in slices if isinstance(s, dict) and s.get("id")] if isinstance(slices, list) else []
    entries = collect(audit_dir)
    paths = Paths(audit_dir)
    by_file, by_prefix = {}, []
    for s in slices:
        for f in s.get("files") or []:
            n = paths.norm(f)
            if not n:
                continue
            if str(f).endswith("/"):
                by_prefix.append((n.rstrip("/") + "/", s["id"]))
            else:
                by_file.setdefault(n, []).append(s["id"])
    result = {s["id"]: [] for s in slices}
    for e in entries:
        ids = list(by_file.get(e["file"], []))
        ids += [i for pre, i in by_prefix if e["file"].startswith(pre) and i not in ids]
        for i in ids:
            result[i].append(e)
    folder = os.path.join(tmp, "scans", "by-slice")
    os.makedirs(folder, exist_ok=True)
    total = 0
    for sid, found in result.items():
        safe = "".join(c if c.isalnum() or c in "_.-" else "_" for c in str(sid))
        with open(os.path.join(folder, safe + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"slice": sid, "findings": found}, fh, indent=1, ensure_ascii=False)
        total += len(found)
    print(json.dumps({"slices": len(result), "entries": total}))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
