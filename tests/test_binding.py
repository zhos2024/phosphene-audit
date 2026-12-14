import hashlib
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from helpers import Sandbox, cases, event_input, pair, profile

from phosphene_audit import report, witness
from phosphene_audit.ledger import scan
from phosphene_audit.oracle import reference
from phosphene_audit.schema import Unknown, canonical, digest, read


def substitute(root, replacement):
    replacement["body"]["source_sha256"] = digest(read(root / "audit.json")["input"])
    replacement["sha256"] = digest(replacement["body"])
    content = canonical(replacement) + b"\n"
    (root / "witness.json").write_bytes(content)
    manifest = read(root / "manifest.json")
    manifest["sha256"]["witness.json"] = hashlib.sha256(content).hexdigest()
    (root / "manifest.json").write_bytes(canonical(manifest) + b"\n")


class Binding(Sandbox):
    def test_lee_valid_failure_substitution(self):
        report.run(self.data, self.p, False, self.root)
        other = witness.create({**self.data, "amp": [1, 1]}, self.p)
        self.assertEqual(witness.replay(other)["first"], "charge")
        substitute(self.root, other)
        with self.assertRaisesRegex(ValueError, "source"):
            witness.replay(other)
        with self.assertRaises(ValueError):
            report.load_run(self.root)
        self.assertEqual(self.cli("replay", "--witness", self.root / "witness.json"), 3)

    @cases(new_pulse=(pair(1, pulse=9),), new_code=(pair(1, x=90),),
           new_end=(pair(1, width=3),))
    def changed_event(self, altered):
        p = profile()
        report.run(event_input(pair(), pair(1), pair(2, 12)), p, False, self.root)
        other = witness.create(event_input(pair(), altered), p)
        substitute(self.root, other)
        self.assertEqual(witness.replay(other)["first"], [0, "max_return"])
        with self.assertRaises(ValueError):
            report.load_run(self.root)
        self.assertEqual(self.cli("replay", "--witness", self.root / "witness.json"), 3)

    def test_wrong_repair_mode(self):
        data = {**self.data, "amp": [1, 1]}
        report.run(data, self.p, True, self.root)
        substitute(self.root, witness.create(data, self.p, False))
        with self.assertRaises(ValueError):
            report.load_run(self.root)

    def test_reduced_topology_substitution(self):
        data = event_input(pair(), pair(1))
        data["events"][0]["group"] = "T"
        report.run(data, profile(), False, self.root)
        altered = event_input(pair())
        altered["events"][0]["group"] = "Other"
        other = witness.create(altered, profile())
        substitute(self.root, other)
        self.assertEqual(witness.replay(other)["first"], [0, "topology"])
        with self.assertRaises(ValueError):
            report.load_run(self.root)

    def test_standalone_reduced_replay(self):
        data = event_input(pair(), pair(1), pair(2, 10))
        w = witness.create(data, profile())
        self.assertNotEqual(digest(w["body"]["input"]), w["body"]["source_sha256"])
        path = self.root / "detached.json"
        path.write_bytes(canonical(w))
        self.assertEqual(self.cli("replay", "--witness", path), 1)

    def test_unlisted_witness(self):
        report.run(event_input(pair()), profile(), False, self.root)
        (self.root / "witness.json").write_bytes(canonical(witness.create(self.data, self.p)))
        with self.assertRaises(ValueError):
            report.load_run(self.root)

    def test_no_partial_bundle_downgrade(self):
        report.run(self.data, self.p, True, self.root)
        (self.root / "manifest.json").unlink()
        self.assertEqual(self.cli("replay", "--witness", self.root / "witness.json"), 3)

    def test_same_id_different_input(self):
        a, b, c = (self.root / x for x in "abc")
        report.run(self.data, self.p, False, a)
        report.run({**self.data, "amp": [1, 1]}, self.p, False, b)
        with self.assertRaisesRegex(ValueError, "source"):
            report.compare(a, b, c)
        self.assertFalse(c.exists())
        self.assertEqual(self.cli("compare", "--mode", "independent", "--before", a,
                                  "--after", b, "--out", c), 1)
        summary = report.load_run(c)["comparison"]
        self.assertEqual(summary["mode"], "independent")
        self.assertNotEqual(summary["before_source_sha256"], summary["after_source_sha256"])
        self.assertEqual(self.cli("replay", "--witness", c / "witness.json"), 1)

    def test_independent_profile_mismatch(self):
        a, b, c = (self.root / x for x in "abc")
        report.run(self.data, self.p, False, a)
        report.run(self.data, {**self.p, "k": 42}, False, b)
        with self.assertRaisesRegex(ValueError, "profile"):
            report.compare(a, b, c, "independent")

    def test_same_source_repair(self):
        a, b, c = (self.root / x for x in "abc")
        report.run(self.data, self.p, False, a)
        report.run({**self.data, "source": "discard"}, self.p, True, b)
        self.assertEqual(report.compare(a, b, c), "PASS")
        self.assertEqual(report.load_run(c)["comparison"]["mode"], "same-source")

    @cases(passing=([.01], False), failing=([1, 1], False), repaired=([.03125]*41, True))
    def protected(self, values, repair):
        data = {**self.data, "amp": values}
        report.run(data, self.p, repair, self.root)
        before = {path: path.read_bytes() for path in self.root.iterdir()}
        with self.assertRaises(ValueError):
            report.run({**data, "id": "second"}, self.p, repair, self.root)
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.iterdir()})

    def test_interrupted_staging(self):
        out = self.root / "new"
        with patch.object(Path, "write_bytes", side_effect=OSError), self.assertRaises(OSError):
            report.run(self.data, self.p, True, out)
        self.assertFalse(out.exists())

    def test_failed_control_commit_rolls_back(self):
        link = Path.hardlink_to

        def link_or_fail(path, target):
            if path.name == "manifest.json" and path.parent == self.root:
                raise OSError("interrupted")
            link(path, target)

        run = report.tables(self.data, self.p, False)
        with patch.object(Path, "hardlink_to", link_or_fail), self.assertRaises(OSError):
            report.write(self.root, run, control=run)
        self.assertEqual({p.name for p in self.root.iterdir()}, {"input", "profile"})


class StructuralParity(TestCase):
    @cases(numeric=({"group": 1}, ValueError), invalid=({"group": "R.1"}, ValueError),
           extra=({"spare": 0}, ValueError), missing=({"group": None, "extra": 1}, Unknown),
           mixed=({"phase": False, "start": None}, Unknown), wrong_type=({"code": []}, ValueError))
    def fields(self, changes, error):
        events = pair()
        events[1].update(changes)
        for check in (reference, scan):
            with self.assertRaises(error):
                check(events, profile())

    def test_non_object(self):
        for check in (reference, scan):
            with self.assertRaises(ValueError):
                check([None], profile())

    def test_missing_group_and_wrong_type(self):
        rows = pair()
        del rows[0]["group"]
        rows[0]["phase"] = False
        for check in (reference, scan):
            with self.assertRaises(Unknown):
                check(rows, profile())
