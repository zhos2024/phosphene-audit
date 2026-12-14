from fractions import Fraction
from unittest import TestCase

from helpers import cases, merge, pair, profile

from phosphene_audit.events import Violation, ticks
from phosphene_audit.ledger import scan
from phosphene_audit.oracle import reference
from phosphene_audit.schema import Unknown


class Events(TestCase):
    @cases(
        unknown_contact=(0, "contact", 9, "topology"), group=(1, "group", "T", "topology"),
        bad_phase=(0, "phase", 2, "range"), before_zero=(0, "start", -1, "range"),
        duration=(0, "end", 0, "range"), overflow=(1, "end", 4097, "range"),
        big_pulse=(1, "pulse", 2**31, "range"), negative_pulse=(0, "pulse", -1, "range"),
        overlap=(1, "start", 1, "overlap"), zero=(0, "code", 0, "code"),
        large=(1, "code", 128, "code"), low=(0, "code", -128, "code"),
        frame=(1, "frame", 1, "deadline"), deadline=(1, "deadline", 81, "deadline"),
        late=(1, "end", 81, "deadline"), sign=(1, "code", -5, "polarity"),
        repeated=(1, "phase", 0, "duplicate"))
    def reject(self, i, key, value, rule):
        rows = pair()
        rows[i][key] = value
        for check in (scan, reference):
            with self.assertRaises(Violation) as ctx:
                check(rows, profile())
            self.assertEqual((ctx.exception.rule, ctx.exception.position), (rule, i))

    @cases(empty=([],), no_close=(pair()[:1],), no_open=(pair()[1:],),
           wrong_pulse=([pair()[0], pair(pulse=1)[1]],),
           nested=([pair()[0], pair(start=2, pulse=1)[0]],))
    def incomplete(self, events):
        for check in (scan, reference):
            with self.assertRaises(Unknown):
                check(events, profile())

    @cases(bool_code=("code", True, ValueError), float_time=("start", 1.0, ValueError),
           missing=("end", None, Unknown))
    def malformed(self, key, value, error):
        rows = pair()
        rows[0][key] = value
        for check in (scan, reference):
            with self.assertRaises(error):
                check(rows, profile())

    def test_order(self):
        for check in (scan, reference):
            with self.assertRaisesRegex(Violation, "order"):
                check(pair(1) + pair(0), profile())

    def test_half_open(self):
        events = merge(pair(), pair(start=4, pulse=1))
        self.assertEqual(scan(events, profile())["peaks"]["max_active"], 1)

    def test_deadline_equality(self):
        self.assertEqual(scan(pair(start=38, width=21, x=1), profile())["status"], "PASS")

    def test_unbalanced(self):
        rows = pair()
        rows[1]["code"] = 99
        self.assertEqual(scan(rows, profile())["pulse_residual"]["0.0"], -2)

    def test_clock(self):
        self.assertEqual(ticks(Fraction(3, 2), Fraction(1, 4)), 6)

    def test_sub_tick(self):
        with self.assertRaises(Unknown):
            ticks(Fraction(1, 3), Fraction(1, 4))

    def test_bad_clock(self):
        with self.assertRaises(ValueError):
            ticks(Fraction(0), Fraction(0))
