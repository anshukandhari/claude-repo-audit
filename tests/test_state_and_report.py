import json, os, tempfile, unittest
from helpers import py, write


class ResumeState(unittest.TestCase):
    def test_state(self):
        d = tempfile.mkdtemp(); t = os.path.join(d, ".repo-audit"); o = os.path.join(d, "docs", "audit")
        write(os.path.join(t, "state", "scanners.json"), {"sha": "abc", "x": 1})
        write(os.path.join(t, "state", "map.json"), {"sha": "old"})
        write(os.path.join(t, "state", "baseline.json"), "{bad", raw=True)
        write(os.path.join(o, "modules", "a_b.md"), "card for abc", raw=True)
        write(os.path.join(o, "modules", "c.md"), "card for old", raw=True)
        write(os.path.join(o, "plans", "T01.md"), "plan", raw=True)
        write(os.path.join(o, "plans", "T02.md"), "", raw=True)
        write(os.path.join(t, "raw", "S1-COR.json"), {"findings": []})
        write(os.path.join(t, "raw", "S1-SEC.json"), "{bad", raw=True)
        write(os.path.join(t, "done", "T01.json"), {"pr": "u"})
        r = py("resume_state.py", d, "abc")
        s = json.loads(r.stdout)
        self.assertEqual(s["scanners"], {"sha": "abc", "x": 1})
        self.assertIsNone(s["map"]); self.assertIsNone(s["baseline"]); self.assertIsNone(s["claudeMd"]); self.assertIsNone(s["themes"])
        self.assertEqual((s["cards"], s["raw"], s["plans"], s["done"]), (["a_b"], ["S1-COR"], ["T01"], {"T01": {"pr": "u"}}))


class Report(unittest.TestCase):
    def test_markdown_outputs(self):
        d = tempfile.mkdtemp(); o = os.path.join(d, "docs", "audit")
        fs = [{"id": "A", "severity": "low", "verdict": "confirmed", "file": "x.py", "line": 2, "claim": "low one", "scenario": "s", "decision": "defer"},
              {"id": "B", "severity": "critical", "verdict": "confirmed", "file": "y.py", "line": 5, "claim": "bad", "scenario": "boom", "fix": "f", "decision": "fix"},
              {"id": "C", "severity": "high", "verdict": "unsure", "file": "z.py", "claim": "maybe", "decision": "escalate"},
              {"id": "D", "severity": "high", "verdict": "unsure", "file": "w.py", "claim": "asked", "decision": "escalate"},
              {"id": "E", "severity": "medium", "verdict": "refuted", "file": "q.py", "claim": "no", "evidence": "guarded", "decision": "drop"}]
        write(os.path.join(o, "findings.json"), fs)
        write(os.path.join(o, "DECISIONS.json"), [{"id": "D01", "kind": "escalate", "question": "Is it?", "options": ["Yes", "No"], "recommendation": "No", "answer": None, "findingIds": ["D"]}])
        r = py("build_report.py", d)
        self.assertEqual(r.returncode, 0, r.stderr)
        md = open(os.path.join(o, "findings.md")).read()
        self.assertLess(md.index("y.py:5"), md.index("x.py:2"))
        unsure = md.split("## Unsure, not yet asked")[1].split("## Refuted")[0]
        self.assertIn("z.py", unsure); self.assertNotIn("w.py", unsure)
        self.assertIn("guarded", md.split("## Refuted")[1])
        dm = open(os.path.join(o, "DECISIONS.md")).read()
        self.assertIn("No  (recommended)", dm)
        self.assertTrue(os.path.exists(os.path.join(o, "report.html")))

    def test_no_md_without_inputs(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "docs", "audit"))
        self.assertEqual(py("build_report.py", d).returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(d, "docs", "audit", "findings.md")))


class Progress(unittest.TestCase):
    def test_stages_and_timings(self):
        d = tempfile.mkdtemp()
        for a in (["stage", "questions"], ["stage", "map", "cards=3"], ["stage", "review", "reviewers=5"], ["stage", "ground", "cards=4"]):
            self.assertEqual(py("progress.py", d, *a).returncode, 0)
        p = json.load(open(os.path.join(d, ".repo-audit", "progress.json")))
        self.assertEqual(p["current"], "review")  # naming an earlier stage again only adds totals
        self.assertEqual(p["stages"]["ground"]["totals"]["cards"], "4")
        self.assertNotIn("map", p["stages"])
        t = py("progress.py", d, "timings").stdout
        self.assertIn("ground", t); self.assertIn("reviewers=5", t)
        self.assertIn("Ground work: scanners, tests, CLAUDE.md check, map", py("progress.py", d, "show").stdout)


if __name__ == "__main__":
    unittest.main()
