import json, os, subprocess, sys, tempfile

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugins", "repo-audit", "scripts")


def script(name):
    return os.path.join(SCRIPTS, name)


def write(path, data, raw=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data if raw else json.dumps(data))


def py(name, *args):
    r = subprocess.run([sys.executable, script(name), *args], capture_output=True, text=True)
    return r
