from fractions import Fraction
from unittest import TestCase

import numpy as np
from helpers import cases

from phosphene_audit.adapters.lee import assess, fixture
from phosphene_audit.numeric import exact


class Numeric(TestCase):
    @cases(
        at_zero=([0], 10, .00005, True), minimum=([1], 10, .00005, True),
        low_frequency=([0], 9, .0001, False), high_frequency=([0], 61, .0001, False),
        low_width=([0], 20, .0000499, False), high_width=([0], 20, .00051, False),
        amplitude=([1.01], 20, .0001, False), negative=([-.01], 20, .0001, False),
        maximum=([.125], 60, .0005, True), charge=([1], 60, .0005, False),
        duty=([0], 500, .0005, False), many=([.001] * 41, 20, .0001, False),
        tiny=([1e-14] * 80, 20, .0001, True))
    def boundary(self, amp, f, w, ok):
        result = exact(np.array(amp), f, w, fixture()["profile"])
        self.assertEqual(result["violation"], not ok)
        self.assertEqual(Fraction(result["q"]), sum(map(Fraction, amp)) * Fraction(w) * f)

    def test_threshold(self):
        a = np.array([1e-12, np.nextafter(1e-12, 1)])
        self.assertEqual(exact(a, 10, .0001, fixture()["profile"])["active"], 1)

    @cases(false_positive=("0.0050000001", "float_fp", .5, 20),
           false_negative=("0.00825", "false_negative", .5, 33))
    def roundoff(self, limit, label, amp, f):
        demo = fixture()
        result = assess({**demo["input"], "amp": [amp], "f_hz": f},
                        {**demo["profile"], "q_max": limit}, True)
        self.assertEqual(result["classes"], [label])
        self.assertFalse(result["repair"]["changed"])
        self.assertEqual(result["after"]["violation"], label == "false_negative")

    def test_exact_limit_equality(self):
        result = exact(np.array([.5]), 32, 1 / 2048,
                       {**fixture()["profile"], "q_max": "1/128"})
        self.assertFalse(result["violation"])

    def test_count_failure_is_not_float(self):
        d = fixture()
        result = assess(d["input"], d["profile"])
        self.assertEqual(result["classes"], ["K_tie"])
        self.assertEqual(result["reference"]["excess"]["active"], "1")
