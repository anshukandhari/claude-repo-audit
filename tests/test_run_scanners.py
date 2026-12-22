import os, subprocess, tempfile, unittest
from helpers import script


class RunScanners(unittest.TestCase):
    def setUp(self):
        self.repo = os.path.realpath(tempfile.mkdtemp()); self.bin = os.path.realpath(tempfile.mkdtemp())
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        for c in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", *c], cwd=self.repo, env=env, check=True)
        self.env = dict(os.environ, PATH=self.bin + ":/usr/bin:/bin")
        # each of these two waits for the other to start, so they only succeed if they run side by side
        self.env["MEET"] = os.path.realpath(tempfile.mkdtemp())
        self.stub("gitleaks", '[ "$2" = "--help" ] && exit 0; for a in "$@"; do last="$a"; done; touch "$MEET/g"; for i in $(seq 200); do [ -e "$MEET/s" ] && break; sleep 0.1; done; [ -e "$MEET/s" ] || exit 1; echo "[]" > "$last"')   # --report-path is last
        self.stub("semgrep", 'touch "$MEET/s"; for i in $(seq 200); do [ -e "$MEET/g" ] && break; sleep 0.1; done; [ -e "$MEET/g" ] || exit 1; out=""; while [ $# -gt 0 ]; do [ "$1" = --output ] && out="$2"; shift; done; echo "{}" > "$out"')
        self.stub("lizard", 'if [ -e "$LIZ_FAIL" ]; then exit 1; fi; echo "1,1,1,1,1,x,y,z,w,1,1"')
        self.env["LIZ_FAIL"] = os.path.join(self.repo, "fail-lizard")
        open(self.env["LIZ_FAIL"], "w").close()

    def stub(self, name, body):
        p = os.path.join(self.bin, name)
        with open(p, "w") as f:
            f.write("#!/bin/bash\n" + body + "\n")
        os.chmod(p, 0o755)

    def run_sc(self, *a):
        return subprocess.run(["/bin/bash", script("run-scanners.sh"), *a], cwd=self.repo, env=self.env, capture_output=True, text=True)

    def summary(self):
        return open(os.path.join(self.repo, ".repo-audit", "scans", "summary.txt")).read()

    def test_parallel_failure_and_missing(self):
        r = self.run_sc()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        s = self.summary()
        self.assertRegex(s, r"OK\s+gitleaks"); self.assertRegex(s, r"OK\s+semgrep")
        self.assertIn("FAILED  lizard", s); self.assertIn("SKIPPED trivy", s); self.assertRegex(s, r"OK\s+git-size")
        self.assertIn("ok=3 failed=1", s)
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".repo-audit", "scans", "LAST_RUN")))
        # fix the failing tool; --missing must not run the good ones again
        os.remove(self.env["LIZ_FAIL"])
        self.stub("gitleaks", "exit 9"); self.stub("semgrep", "exit 9")
        r = self.run_sc("--missing")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.summary()
        self.assertRegex(s, r"OK\s+gitleaks"); self.assertRegex(s, r"OK\s+semgrep"); self.assertRegex(s, r"OK\s+lizard")
        self.assertNotIn("FAILED", s)
        self.assertTrue(os.path.exists(os.path.join(self.repo, ".repo-audit", "scans", "LAST_RUN")))

    def test_missing_reruns_tool_that_failed(self):
        self.stub("gitleaks", "exit 9")
        self.stub("semgrep", "exit 9")   # no partner to wait for in this test
        self.run_sc()
        self.assertIn("FAILED  gitleaks", self.summary())
        self.stub("gitleaks", 'for a in "$@"; do last="$a"; done; echo "[]" > "$last"')
        self.run_sc("--missing")
        self.assertRegex(self.summary(), r"OK\s+gitleaks")


if __name__ == "__main__":
    unittest.main()
