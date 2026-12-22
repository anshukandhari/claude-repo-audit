import os, subprocess, sys, tempfile, time, unittest
from helpers import script


class WithLock(unittest.TestCase):
    def test_serialises_and_passes_exit_code(self):
        d = tempfile.mkdtemp(); lock = os.path.join(d, "sub", "x.lock"); log = os.path.join(d, "log")
        body = f"import time;f=open({log!r},'a');f.write('start\\n');f.flush();time.sleep(0.6);f.write('end\\n');f.close()"
        ps = [subprocess.Popen([sys.executable, script("with_lock.py"), lock, "--", sys.executable, "-c", body]) for _ in range(2)]
        for p in ps:
            self.assertEqual(p.wait(), 0)
        self.assertEqual(open(log).read().split(), ["start", "end", "start", "end"])
        r = subprocess.run([sys.executable, script("with_lock.py"), lock, "--", sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(r.returncode, 7)
        r = subprocess.run([sys.executable, script("with_lock.py"), lock, "--", "no-such-command-xyz"], capture_output=True)
        self.assertEqual(r.returncode, 127)


if __name__ == "__main__":
    unittest.main()
