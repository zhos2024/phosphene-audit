import hashlib
import os
import subprocess
import sys

from helpers import Sandbox, cases, event_input, pair, profile

from phosphene_audit import report, witness
from phosphene_audit.schema import digest, read


class Witness(Sandbox):
    def test_roundtrip(self):
        w = witness.create(self.data, self.p)
        self.assertEqual(witness.replay(w)["first"], "active")

    def test_reduce_contacts_and_time(self):
        data = event_input(pair(), pair(1), pair(2, 8), pair(0, 20, pulse=1))
        w = witness.create(data, profile())
        self.assertEqual(len(w["body"]["input"]["events"]), 4)
        self.assertEqual(witness.replay(w)["first"], [0, "max_return"])

    def test_preserve_window_warmup(self):
        data = event_input(pair(start=40), pair(start=45, pulse=1), pair(start=70, pulse=2))
        w = witness.create(data, profile(window=10, max_abs_window=500, max_square_window=100000))
        self.assertEqual(len(w["body"]["input"]["events"]), 4)
        self.assertEqual(witness.replay(w)["first"], [47, "max_abs_window.0"])

    def test_invalid_schedule(self):
        data = event_input(pair())
        data["events"][1]["start"] = 1
        w = witness.create(data, profile())
        self.assertEqual(witness.replay(w)["first"], [1, "overlap"])

    def test_digest_tamper(self):
        w = witness.create(self.data, self.p)
        w["body"]["input"]["amp"][0] = .2
        with self.assertRaisesRegex(ValueError, "digest"):
            witness.replay(w)

    def test_rehashed_tamper(self):
        w = witness.create(self.data, self.p)
        w["body"]["expected"]["first"] = "duty"
        w["sha256"] = digest(w["body"])
        with self.assertRaisesRegex(ValueError, "disagreement"):
            witness.replay(w)

    def test_pass_is_not_failure(self):
        with self.assertRaises(ValueError):
            witness.create(event_input(pair()), profile())

    def test_private_source(self):
        self.data["source"] = str(self.root.resolve() / "personal.json")
        report.run(self.data, self.p, True, self.root)
        for name in ("manifest.json", "witness.json", "audit.json", "report.md"):
            content = (self.root / name).read_bytes()
            self.assertNotIn(self.root.name.encode(), content)
            self.assertNotIn(b"personal.json", content)

    def test_split_tables(self):
        report.run(self.data, self.p, True, self.root)
        result = report.load_run(self.root)
        self.assertTrue(result["original"]["violation"])
        self.assertTrue(result["exact"]["violation"])
        self.assertEqual(result["repair"]["removed"], 1)
        self.assertEqual(result["residual"], {})
        self.assertTrue((self.root / "witness.json").exists())

    def test_correction_witness(self):
        self.data["amp"] = [.5]
        self.p["q_max"] = "0.0050000001"
        self.assertEqual(report.run(self.data, self.p, True, self.root), "PASS")
        w = read(self.root / "witness.json")
        self.assertEqual(w["body"]["criterion"], "original")
        self.assertEqual(witness.replay(w)["exact_status"], "PASS")
        self.assertFalse(report.load_run(self.root)["repair"]["changed"])

    def test_incomplete_witness(self):
        with self.assertRaises(ValueError):
            witness.replay({})

    def test_residual_charge(self):
        self.data["amp"] = [1, 1]
        result = report.tables(self.data, self.p, True)
        self.assertEqual(result["status"], "FAIL")
        self.assertNotEqual(result["residual"]["charge"], "0")
        self.assertFalse(result["repair"]["changed"])

    def test_unknown(self):
        del self.data["pw_s"]
        self.assertEqual(report.run(self.data, self.p, True, self.root), "UNKNOWN")
        self.assertFalse((self.root / "witness.json").exists())

    def test_stale(self):
        report.run(self.data, self.p, False, self.root)
        with self.assertRaises(ValueError):
            report.run(event_input(pair()), profile(), False, self.root)

    def test_residual_balance(self):
        d = event_input(pair())
        d["events"][1]["code"] = 60
        self.assertEqual(report.tables(d, profile(), False)["residual"]["balance"], 80)

    def test_residual_schedule(self):
        d = event_input(pair())
        d["events"][1]["phase"] = 0
        self.assertEqual(report.tables(d, profile(), False)["residual"]["duplicate"]["position"], 1)

    def test_residual_return(self):
        d = event_input(pair(), pair(1))
        self.assertEqual(report.tables(d, profile(), False)["residual"],
                         {"max_return": 50, "max_square_window": 80000})

    @cases(report=("report.md",), audit=("audit.json",), witness=("witness.json",))
    def altered(self, file):
        report.run(self.data, self.p, False, self.root)
        (self.root / file).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            report.load_run(self.root)

    def test_fresh_processes(self):
        program = """
from phosphene_audit.adapters.lee import fixture
from phosphene_audit.ledger import Stream
from phosphene_audit.schema import canonical
from phosphene_audit.witness import create
import sys
s = Stream(fixture('shared-return'))
rows = [dict(start=t,end=t+2,frame=0,deadline=80,code=100 if j else -100,
        pulse=0,phase=j,group='R',contact=c) for j,t in enumerate([0,2]) for c in range(2)]
n = int(sys.argv[1])
for i in range(0,len(rows),n):
    s.feed(rows[i:i+n])
d = fixture()
sys.stdout.buffer.write(canonical([s.finish(),create(d['input'],d['profile'])]))
"""
        outputs = [subprocess.check_output(
            [sys.executable, "-B", "-c", program, n],
            env=dict(os.environ, PYTHONHASHSEED=n, PYTHONPATH=os.pathsep.join(sys.path)))
            for n in ("1", "7")]
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(*[hashlib.sha256(data).hexdigest() for data in outputs])
        self.assertIn(b"max_return", outputs[0])

    def test_manifest_hashes(self):
        report.run(self.data, self.p, False, self.root)
        for name, expected in read(self.root / "manifest.json")["sha256"].items():
            self.assertEqual(hashlib.sha256((self.root / name).read_bytes()).hexdigest(), expected)
            self.assertTrue((self.root / name).read_bytes().endswith(b"\n"))
