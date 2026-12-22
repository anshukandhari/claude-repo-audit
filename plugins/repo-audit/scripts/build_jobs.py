#!/usr/bin/env python3
"""Turn reviewer findings into blind refuter jobs.

Usage: build_jobs.py <audit_dir> [--expected p1,p2,...] [--max-jobs N]
Reads  .repo-audit/raw/<prefix>.json         ({"findings":[...]})
       .repo-audit/verdicts/v-<n>.json       (existing verdicts, so finished claims are not checked again)
Writes .repo-audit/jobs/j-<n>.json           ({"claims":[{"id","file","line","claim","scenario","kind"}]}, nothing else)
Prints {"missing","findings","toCheck","jobs","jobNumbers","droppedJobs"}.
Rules: critical/high/medium are checked, low only when kind == "dead_code". Up to 4 claims per job, grouped by file.
A critical claim needs two verdicts and goes into two separate jobs. Most severe jobs come first; --max-jobs cuts the tail.
"""
import glob, json, os, re, sys

SEV = ["critical", "high", "medium", "low"]
PER_JOB = 4
JOB_KEYS = ("id", "file", "line", "claim", "scenario", "kind")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def sev_of(f):
    s = str(f.get("severity", "")).lower()
    return s if s in SEV else None


def main(argv):
    if not argv:
        sys.exit(__doc__)
    audit_dir, expected, max_jobs = argv[0], [], None
    i = 1
    while i < len(argv):
        if argv[i] == "--expected" and i + 1 < len(argv):
            expected = [x for x in argv[i + 1].split(",") if x]
            i += 2
        elif argv[i] == "--max-jobs" and i + 1 < len(argv):
            max_jobs = int(argv[i + 1])
            i += 2
        else:
            sys.exit(__doc__)
    tmp = os.path.join(audit_dir, ".repo-audit")

    readable, findings, seen = set(), [], set()
    for p in sorted(glob.glob(os.path.join(tmp, "raw", "*.json"))):
        data = load(p)
        if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
            continue
        readable.add(os.path.splitext(os.path.basename(p))[0])
        for f in data["findings"]:
            if isinstance(f, dict) and f.get("id") and f["id"] not in seen:
                seen.add(f["id"])
                findings.append(f)
    missing = [p for p in expected if p not in readable]

    have, highest = {}, 0
    for p in glob.glob(os.path.join(tmp, "verdicts", "v-*.json")):
        m = re.fullmatch(r"v-(\d+)\.json", os.path.basename(p))
        if m:
            highest = max(highest, int(m.group(1)))
        data = load(p)
        for v in data if isinstance(data, list) else [data]:
            if isinstance(v, dict) and v.get("id"):
                have[v["id"]] = have.get(v["id"], 0) + 1

    to_check = []
    for f in findings:
        s = sev_of(f)
        if s is None or not f.get("file") or not f.get("scenario"):
            continue
        if s == "low" and f.get("kind") != "dead_code":
            continue
        need = (2 if s == "critical" else 1) - have.get(f["id"], 0)
        if need > 0:
            to_check.append((f, s, need))
    to_check.sort(key=lambda t: (SEV.index(t[1]), str(t[0]["file"]), str(t[0].get("line") or ""), str(t[0]["id"])))

    def pack(items):
        return [items[k:k + PER_JOB] for k in range(0, len(items), PER_JOB)]

    first = pack([t for t in to_check])
    second = pack([t for t in to_check if t[2] >= 2])  # criticals with no verdict yet: a second, separate job
    jobs = first + second
    jobs.sort(key=lambda j: min(SEV.index(t[1]) for t in j))  # stable: severe first, first pass before second

    total = len(jobs)
    if max_jobs is not None:
        jobs = jobs[:max(0, max_jobs)]

    jdir = os.path.join(tmp, "jobs")
    os.makedirs(jdir, exist_ok=True)
    for p in glob.glob(os.path.join(jdir, "j-*.json")):
        os.remove(p)
    numbers = []
    for k, job in enumerate(jobs):
        n = highest + 1 + k
        claims = []
        for f, _, _ in job:
            c = dict(f)
            c["claim"] = f.get("claim") or f.get("class") or ""
            claims.append({key: c.get(key, "") if key != "line" else c.get("line") for key in JOB_KEYS})
        with open(os.path.join(jdir, f"j-{n}.json"), "w", encoding="utf-8") as fh:
            json.dump({"claims": claims}, fh, indent=1, ensure_ascii=False)
        numbers.append(n)
    print(json.dumps({"missing": missing, "findings": len(findings), "toCheck": len(to_check),
                      "jobs": len(jobs), "jobNumbers": numbers, "droppedJobs": total - len(jobs)}))


if __name__ == "__main__":
    main(sys.argv[1:])
