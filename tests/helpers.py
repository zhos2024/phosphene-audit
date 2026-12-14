"""Small test data builders. Each named case is collected by unittest and pytest."""

import functools
import inspect
import operator
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from phosphene_audit.adapters.lee import fixture
from phosphene_audit.cli import main
from phosphene_audit.schema import canonical


def cases(**examples):
    def register(function):
        scope = inspect.currentframe().f_back.f_locals
        for name, args in examples.items():
            def run(self, values=args):
                function(self, *values)
            scope["test_" + function.__name__ + "_" + name] = run
        return function
    return register


def profile(**updates):
    return {**fixture("shared-return"), **updates}


def pair(c=0, start=0, width=2, x=100, pulse=0, gap=0):
    frame = start // 40
    return [{"contact": c, "pulse": pulse, "phase": j, "code": code, "frame": frame,
                 "group": "T" if c == 2 else "R", "start": t, "end": t + width, "deadline": (frame + 2) * 40}
            for j, (t, code) in enumerate([(start, -x), (start + width + gap, x)])]


def merge(*pairs):
    return sorted(functools.reduce(operator.iadd, pairs, []), key=lambda e: (e["start"], e["contact"], e["pulse"], e["phase"]))


def event_input(*pairs):
    return {"version": 1, "kind": "events", "id": "events1", "events": merge(*pairs)}


class Sandbox(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        demo = fixture()
        self.data, self.p = demo["input"], demo["profile"]
        self.store()

    def store(self):
        for key, value in [("input", self.data), ("profile", self.p)]:
            (self.root / key).write_bytes(canonical(value))

    def cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main([str(x) for x in args])

    def invoke(self, name, out="result"):
        extra = [] if name == "validate" else ["--out", self.root / out]
        return self.cli(name, "--input", self.root / "input", "--profile", self.root / "profile", *extra)
