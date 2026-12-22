#!/usr/bin/env python3
"""Run a command while holding an exclusive lock. Works on macOS and Linux (no flock needed).

Usage: with_lock.py <lockfile> -- <command...>
Waits until the lock is free, runs the command, passes its exit code through. Creates the lock file's folder.
"""
import fcntl, os, subprocess, sys


def main(argv):
    if len(argv) < 4 or argv[2] != "--":
        sys.stderr.write(__doc__)
        return 2
    lockfile, cmd = argv[1], argv[3:]
    folder = os.path.dirname(os.path.abspath(lockfile))
    os.makedirs(folder, exist_ok=True)
    with open(lockfile, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            rc = subprocess.call(cmd)
        except FileNotFoundError:
            sys.stderr.write(f"with_lock: command not found: {cmd[0]}\n")
            return 127
        except PermissionError:
            sys.stderr.write(f"with_lock: cannot run: {cmd[0]}\n")
            return 126
    return 128 - rc if rc < 0 else rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
