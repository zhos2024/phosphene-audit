from fractions import Fraction
from unittest import TestCase

import numpy as np
from helpers import cases

from phosphene_audit.projection import priority, project


class Projection(TestCase):
    @cases(empty=([], 0), zero=([0, 0], 0), one=([.5], 1), strict=([1, 2, 3], 2),
           none=([1, 1], 0), tied=([.5] * 41, 40), equal=([1] * 40, 40),
           tiny=([1e-15, 1], 0), matrix=([[1, 2], [3, 4]], 3), negative=([-1, .1], 0),
           wide=([1, 2, 3], 80), zeros=([0, 1, 0, 1], 1), mixed=([2, 1, 1, 0], 2))
    def projection(self, values, k):
        x = np.array(values, dtype=np.float32)
        before = x.tobytes()
        fixed, cost = project(x, k, 42)
        self.assertEqual(before, x.tobytes())
        self.assertEqual(fixed.shape, x.shape)
        self.assertEqual(fixed.dtype, x.dtype)
        self.assertFalse(np.shares_memory(x, fixed))
        self.assertEqual(project(fixed, k, 42)[0].tobytes(), fixed.tobytes())
        self.assertEqual(cost["removed"], max(0, int((x > 1e-12).sum()) - k))
        self.assertEqual(sum(Fraction(float(v)) for v in (x - fixed).flat), Fraction(cost["l1"]))
        self.assertEqual(sorted(fixed[fixed > 1e-12], reverse=True),
                         sorted(x[x > 1e-12], reverse=True)[:k])
        if not cost["removed"]:
            self.assertEqual(fixed.tobytes(), before)

    @cases(nan=([np.nan], 1, 0), inf=([np.inf], 1, 1), negative=([1.], -1, 0),
           bad_seed=([1.], 2, -1), bool=([1.], True, 1), int_dtype=([1], 1, 1))
    def invalid(self, amp, k, seed):
        with self.assertRaises(ValueError):
            project(np.array(amp), k, seed)

    def test_independent_key(self):
        for seed in (42, 43):
            x, _ = project(np.ones(30), 4, seed)
            self.assertEqual(set(np.flatnonzero(x)), set(priority(30, seed)[:4]))
        self.assertNotEqual(priority(30, 42), priority(30, 43))

    def test_non_contiguous(self):
        a = np.arange(12, dtype=float).reshape(3, 4).T
        x, _ = project(a, 1, 1)
        self.assertEqual(x.sum(), 11)
