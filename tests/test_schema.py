from unittest import TestCase

from helpers import Sandbox, cases, event_input, pair, profile

from phosphene_audit.adapters.lee import fixture
from phosphene_audit.schema import Unknown, canonical, read, record


class Schema(TestCase):
    @cases(
        old=("version", 0, Unknown), bool_version=("version", True, Unknown),
        mismatched=("kind", "events", Unknown), id=("id", "bad/name", ValueError),
        blank=("id", "", ValueError), numeric_id=("id", 1, ValueError),
        bad_dtype=("dtype", "int8", Unknown), empty=("amp", [], ValueError),
        nested=("amp", [[1]], ValueError), string=("amp", ["1"], ValueError),
        boolean=("amp", [True], ValueError), nan=("pw_s", float("nan"), ValueError),
        inf=("amp", [float("inf")], ValueError), frequency=("f_hz", None, Unknown),
        extra=("other", 1, ValueError), absent=("amp", None, Unknown))
    def parameter(self, key, value, error):
        d = fixture()
        with self.assertRaises(error):
            record({**d["input"], key: value}, d["profile"])

    @cases(version=("version", 2, Unknown), missing=("code_uA", None, Unknown),
           unit=("tick_ms", 0.25, ValueError), zero=("tick_ms", "0", ValueError),
           fraction=("tick_ms", "1/0", ValueError), negative=("max_total", -1, ValueError),
           reserved=("groups", {"0": "all"}, ValueError), contact=("groups", {"01": "X"}, ValueError),
           alias=("groups", {"1": "2"}, ValueError), no_topology=("groups", {}, ValueError),
           endpoint=("interval", "closed", Unknown), width=("window", True, ValueError),
           bad_kind=("kind", "raw", Unknown), units=("code_uA", 0, ValueError))
    def contract(self, field, value, error):
        with self.assertRaises(error):
            record(event_input(pair()), profile(**{field: value}))

    def test_no_guessing_width_unit(self):
        d = fixture()
        d["profile"]["width_unit"] = "ms"
        with self.assertRaises(Unknown):
            record(d["input"], d["profile"])

    def test_canonical(self):
        self.assertEqual(canonical({"b": 1, "a": 2}), b'{"a":2,"b":1}')


class Parsing(Sandbox):
    @cases(duplicate=(b'{"a":1,"a":2}',), nan=(b'{"k":NaN}',), array=(b'[]',))
    def invalid(self, raw):
        path = self.root / "input"
        path.write_bytes(raw)
        with self.assertRaises(ValueError):
            read(path)
