import importlib.util
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from helpers import Sandbox, event_input, pair, profile

from phosphene_audit.schema import read


class Commands(Sandbox):
    def test_validate(self):
        self.assertEqual(self.invoke("validate"), 1)

    def test_pass(self):
        self.data["amp"] = [0.01]
        self.store()
        self.assertEqual(self.invoke("audit"), 0)
        self.assertFalse((self.root / "result/witness.json").exists())

    def test_repair(self):
        self.assertEqual(self.invoke("repair"), 0)
        self.assertEqual(read(self.root / "result/audit.json")["repair"]["removed"], 1)

    def test_compare(self):
        self.assertEqual(self.invoke("audit", "a"), 1)
        self.assertEqual(self.invoke("repair", "b"), 0)
        self.assertEqual(self.cli("compare", "--before", self.root / "a", "--after",
                                  self.root / "b/audit.json", "--out", self.root / "c"), 0)
        self.assertTrue(read(self.root / "c/audit.json")["comparison"]["output_changed"])

    def test_mismatch(self):
        self.invoke("audit", "a")
        self.data["id"] = "another"
        self.store()
        self.invoke("repair", "b")
        self.assertEqual(self.cli("compare", "--before", self.root / "a", "--after",
                                  self.root / "b", "--out", self.root / "c"), 3)

    def test_replay(self):
        self.invoke("audit")
        self.assertEqual(self.cli("replay", "--witness", self.root / "result/witness.json"), 1)

    def test_corrupt(self):
        self.invoke("audit")
        w = self.root / "result/witness.json"
        w.write_bytes(w.read_bytes().replace(b"tie41", b"tie42"))
        self.assertEqual(self.cli("replay", "--witness", w), 3)

    def test_unknown(self):
        del self.p["width_unit"]
        self.store()
        self.assertEqual(self.invoke("validate"), 2)

    def test_missing_field(self):
        self.data, self.p = event_input(pair()[:1]), profile()
        self.store()
        self.assertEqual(self.invoke("audit"), 2)

    def test_unknown_comparison(self):
        del self.data["pw_s"]
        self.store()
        self.invoke("audit", "a")
        self.assertEqual(self.cli("compare", "--before", self.root / "a", "--after",
                                  self.root / "a", "--out", self.root / "c"), 2)

    def test_bad_json(self):
        (self.root / "input").write_bytes(b"[")
        self.assertEqual(self.invoke("audit"), 3)

    def test_invalid_command(self):
        self.assertEqual(self.cli("wrong"), 3)

    def test_lee_demo(self):
        self.assertEqual(self.cli("demo", "--case", "lee-tie", "--out", self.root), 0)
        self.assertTrue((self.root / "report.md").is_file())

    def test_return_demo(self):
        installed = importlib.util.find_spec("pulse2percept") is not None
        self.assertEqual(self.cli("demo", "--case", "shared-return", "--out", self.root),
                         1 if installed else 2)
        if installed:
            self.assertEqual(read(self.root / "opposed/audit.json")["status"], "PASS")
            self.assertEqual(read(self.root / "audit.json")["status"], "FAIL")

    def test_module_entry(self):
        version = subprocess.check_output(
            [sys.executable, "-B", "-m", "phosphene_audit", "--version"],
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)))
        self.assertEqual(version.strip(), b"1.0.0")

    def test_package(self):
        config = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())
        project = config["project"]
        self.assertEqual(project["version"], "1.0.0")
        self.assertEqual(project["dependencies"], ["numpy>=2"])
        self.assertEqual(project["scripts"]["phosphene-audit"], "phosphene_audit.cli:main")
        self.assertEqual(project["optional-dependencies"]["p2p"], ["pulse2percept==0.11.0"])
