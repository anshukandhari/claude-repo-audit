import glob, json, os, tempfile, unittest
from helpers import py, write

ALLOWED = {"id", "file", "line", "claim", "scenario", "kind"}


def finding(i, sev, file="a.py", **kw):
    f = {"id": i, "lens": "correctness", "severity": sev, "file": file, "line": 1, "claim": "c " + i, "code": "SECRETCODE", "scenario": "s " + i,
         "fix": "SECRETFIX", "effort": "S", "class": "cls", "kind": "bug"}
    f.update(kw)
    return f


class BuildJobs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.t = os.path.join(self.d, ".repo-audit")

    def raw(self, prefix, findings):
        write(os.path.join(self.t, "raw", prefix + ".json"), {"findings": findings})

    def run_jobs(self, *a):
        r = py("build_jobs.py", self.d, *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def jobs(self):
        out = {}
        for p in glob.glob(os.path.join(self.t, "jobs", "j-*.json")):
            with open(p) as f:
                out[os.path.basename(p)] = json.load(f)
        return out

    def test_missing_and_broken(self):
        self.raw("S1-COR", [finding("F1", "high")])
        write(os.path.join(self.t, "raw", "S1-SEC.json"), "{broken", raw=True)
        res = self.run_jobs("--expected", "S1-COR,S1-SEC,S1-DES")
        self.assertEqual(res["missing"], ["S1-SEC", "S1-DES"])
        self.assertEqual(res["findings"], 1)

    def test_criticals_two_separate_jobs(self):
        self.raw("S1-COR", [finding("C1", "critical"), finding("C2", "critical", "b.py"), finding("H1", "high")])
        res = self.run_jobs()
        self.assertEqual(res["toCheck"], 3)
        where = {}
        for name, j in self.jobs().items():
            for c in j["claims"]:
                where.setdefault(c["id"], []).append(name)
        self.assertEqual(len(where["C1"]), 2)
        self.assertEqual(len(set(where["C1"])), 2)
        self.assertEqual(len(set(where["C2"])), 2)
        self.assertEqual(len(where["H1"]), 1)

    def test_job_files_only_allowed_keys_and_limits(self):
        fs = [finding(f"M{i}", "medium", "same.py", claim=None) for i in range(9)]
        fs.append(finding("L1", "low"))              # low, not dead code: skipped
        fs.append(finding("L2", "low", kind="dead_code", claim=None))
        self.raw("S1-COR", fs)
        res = self.run_jobs()
        self.assertEqual(res["toCheck"], 10)
        self.assertEqual(res["jobs"], 3)
        for j in self.jobs().values():
            self.assertLessEqual(len(j["claims"]), 4)
            self.assertEqual(set(j), {"claims"})
            for c in j["claims"]:
                self.assertEqual(set(c), ALLOWED)
                self.assertEqual(c["claim"], "cls")  # falls back to class
        self.assertNotIn("SECRET", json.dumps(self.jobs()))

    def test_verified_claims_skipped_and_numbering(self):
        self.raw("S1-COR", [finding("H1", "high"), finding("H2", "high", "b.py"), finding("C1", "critical", "c.py")])
        write(os.path.join(self.t, "verdicts", "v-7.json"), [{"id": "H1", "verdict": "confirmed"}, {"id": "C1", "verdict": "confirmed"}])
        res = self.run_jobs()
        self.assertEqual(res["toCheck"], 2)  # H1 done; C1 needs one more; H2 open
        ids = [c["id"] for j in self.jobs().values() for c in j["claims"]]
        self.assertEqual(sorted(ids), ["C1", "H2"])
        self.assertEqual(res["jobNumbers"][0], 8)
        write(os.path.join(self.t, "verdicts", "v-8.json"), [{"id": "H2", "verdict": "refuted"}, {"id": "C1", "verdict": "confirmed"}])
        res = self.run_jobs()
        self.assertEqual((res["toCheck"], res["jobs"], self.jobs()), (0, 0, {}))

    def test_max_jobs_cuts_tail(self):
        self.raw("S1-COR", [finding(f"M{i}", "medium", f"m{i}.py") for i in range(5)] + [finding("C1", "critical", "c.py")])
        res = self.run_jobs("--max-jobs", "2")
        self.assertEqual((res["jobs"], res["droppedJobs"]), (2, 1))
        ids = sorted(c["id"] for j in self.jobs().values() for c in j["claims"])
        self.assertEqual(ids.count("C1"), 2)


if __name__ == "__main__":
    unittest.main()
