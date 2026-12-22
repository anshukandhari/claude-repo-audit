#!/usr/bin/env python3
"""List what a repo-audit run has already finished on disk, so a relaunch can skip it.

Usage: resume_state.py <audit_dir> <sha>   (prints one JSON object)
A state file or card counts only if it parses and belongs to <sha>.
"""
import glob, json, os, sys


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def stem(path):
    return os.path.splitext(os.path.basename(path))[0]


def main(audit_dir, sha):
    tmp, out = os.path.join(audit_dir, ".repo-audit"), os.path.join(audit_dir, "docs", "audit")

    def state(name):
        data = load(os.path.join(tmp, "state", name + ".json"))
        return data if isinstance(data, dict) and data.get("sha") == sha else None

    cards = []
    for p in sorted(glob.glob(os.path.join(out, "modules", "*.md"))):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                if sha and sha in f.read():
                    cards.append(stem(p))
        except OSError:
            pass
    raw = []
    for p in sorted(glob.glob(os.path.join(tmp, "raw", "*.json"))):
        data = load(p)
        if isinstance(data, dict) and isinstance(data.get("findings"), list):
            raw.append(stem(p))
    plans = [stem(p) for p in sorted(glob.glob(os.path.join(out, "plans", "*.md"))) if os.path.getsize(p) > 0]
    done = {}
    for p in sorted(glob.glob(os.path.join(tmp, "done", "*.json"))):
        data = load(p)
        if data is not None:
            done[stem(p)] = data
    print(json.dumps({
        "sha": sha,
        "scanners": state("scanners"),
        "baseline": state("baseline"),
        "claudeMd": state("claude-md"),
        "map": state("map"),
        "cards": cards,
        "raw": raw,
        "plans": plans,
        "themes": state("themes"),
        "decisions": state("decisions"),
        "done": done,
    }))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
