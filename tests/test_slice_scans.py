import json, os, tempfile, unittest
from helpers import py, write


class SliceScans(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.t = os.path.join(self.d, ".repo-audit")
        write(os.path.join(self.t, "slices.json"), [{"id": "S001", "files": ["src/a.py", "src/b.py"]}, {"id": "S002", "files": ["ci/"]}])

    def scan(self, name, data, raw=False):
        write(os.path.join(self.t, "scans", name), data, raw)

    def out(self, sid):
        with open(os.path.join(self.t, "scans", "by-slice", sid + ".json")) as f:
            return json.load(f)

    def test_all_formats_and_broken_files(self):
        d = self.d
        self.scan("semgrep.json", {"results": [{"check_id": "r1", "path": d + "/src/a.py", "start": {"line": 3}, "extra": {"severity": "ERROR", "message": "bad", "lines": "SECRET"}}]})
        self.scan("trivy.json", {"Results": [{"Target": "src/b.py", "Vulnerabilities": [{"VulnerabilityID": "CVE-1", "PkgName": "x", "InstalledVersion": "1", "Severity": "CRITICAL", "Title": "t"}],
                                              "Secrets": [{"RuleID": "aws", "StartLine": 9, "Severity": "HIGH", "Title": "AWS key", "Match": "AKIASECRETVALUE"}]}]})
        self.scan("osv.json", {"results": [{"source": {"path": "src/a.py"}, "packages": [{"package": {"name": "p", "version": "1"}, "vulnerabilities": [{"id": "GHSA-1", "summary": "s"}], "groups": [{"ids": ["GHSA-1"], "max_severity": "9.8"}]}]}]})
        self.scan("gitleaks.json", [{"RuleID": "generic", "File": "src/a.py", "StartLine": 5, "Secret": "TOPSECRET", "Match": "TOPSECRET", "Description": "d"}])
        self.scan("jscpd/jscpd-report.json", {"duplicates": [{"lines": 12, "firstFile": {"name": "src/a.py", "start": 1, "end": 12}, "secondFile": {"name": "ci/x.yml", "start": 4, "end": 15}}]})
        self.scan("checkov.json", [{"check_type": "k8s", "results": {"failed_checks": [{"check_id": "CKV_1", "check_name": "n", "file_path": "/ci/x.yml", "file_line_range": [2, 8]}]}}])
        self.scan("actionlint.txt", "ci/x.yml:7:3: bad thing [expression]\nnoise\n", raw=True)
        self.scan("zizmor.json", [{"ident": "template-injection", "desc": "inj", "determinations": {"severity": "High"}, "locations": [{"symbolic": {"key": {"Local": {"given_path": "ci/x.yml"}}}, "concrete": {"location": {"start_point": {"row": 9, "column": 1}}}}]}])
        self.scan("lizard.csv", '10,20,50,2,12,"f@3-14@src/a.py","src/a.py","func","func(a)",3,14\n5,2,10,1,6,"g@1-6@src/a.py","src/a.py","g","g()",1,6\n', raw=True)
        r = py("slice_scans.py", d)
        self.assertEqual(r.returncode, 0, r.stderr)
        s1, s2 = self.out("S001")["findings"], self.out("S002")["findings"]
        tools1 = {e["tool"] for e in s1}
        self.assertEqual(tools1, {"semgrep", "trivy", "osv-scanner", "gitleaks", "jscpd", "lizard"})
        tools2 = {e["tool"] for e in s2}
        self.assertEqual(tools2, {"jscpd", "checkov", "actionlint", "zizmor"})
        self.assertEqual(next(e for e in s1 if e["tool"] == "semgrep")["file"], "src/a.py")  # normalised
        self.assertEqual(next(e for e in s1 if e["tool"] == "osv-scanner")["severity"], "critical")
        self.assertEqual(next(e for e in s2 if e["tool"] == "zizmor")["line"], 10)
        self.assertEqual(next(e for e in s2 if e["tool"] == "checkov")["file"], "ci/x.yml")
        self.assertEqual(len([e for e in s1 if e["tool"] == "lizard"]), 1)
        blob = json.dumps([s1, s2])
        for secret in ("TOPSECRET", "AKIASECRETVALUE", "SECRET\""):
            self.assertNotIn(secret, blob)
        for e in s1 + s2:
            self.assertEqual(set(e), {"tool", "file", "line", "rule", "severity", "message"})
        self.assertEqual(json.loads(r.stdout), {"slices": 2, "entries": len(s1) + len(s2)})

    def test_broken_and_missing_files(self):
        self.scan("semgrep.json", "{not json", raw=True)
        self.scan("trivy.json", "[1,2,3]", raw=True)
        self.scan("gitleaks.json", "", raw=True)
        r = py("slice_scans.py", self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"slices": 2, "entries": 0})
        self.assertEqual(self.out("S001"), {"slice": "S001", "findings": []})


if __name__ == "__main__":
    unittest.main()
