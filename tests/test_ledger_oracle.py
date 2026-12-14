import random
from unittest import TestCase

from helpers import cases, merge, pair, profile

from phosphene_audit.ledger import Stream, scan
from phosphene_audit.oracle import reference
from phosphene_audit.schema import canonical


def schedules(seed):
    rng = random.Random(seed)
    p = profile()
    for _ in range(10_000):
        limits = dict(p, window=rng.randint(1, 14), max_active=rng.randrange(4),
                      max_total=rng.randrange(350), max_return=rng.randrange(260),
                      max_abs_window=rng.randrange(1500), max_square_window=rng.randrange(150000))
        trains = []
        for c in rng.sample(range(3), rng.randint(1, 3)):
            t = rng.randrange(8)
            for j in range(rng.randint(1, 3)):
                x = rng.choice([-1, 1]) * rng.randint(1, 127)
                pulse = pair(c, t, rng.randint(1, 4), x, j, rng.randrange(3))
                if rng.random() < .2:
                    pulse[1]["code"] = 1 if x > 0 else -1
                trains.append(pulse)
                t = pulse[1]["end"] + rng.randrange(6)
        yield merge(*trains), limits


class Differential(TestCase):
    def test_ten_thousand(self):
        for index, (rows, p) in enumerate(schedules(20261213)):
            self.assertEqual(reference(rows, p), scan(rows, p), (index, rows, p))

    @cases(single=([1],), pairs=([2],), odd=([3],), seven=([7],),
           irregular=([1, 5, 2, 6],), long=([9, 1],))
    def chunks(self, widths):
        p = profile(window=10)
        events = merge(*(pair(c, j * 6 + c, pulse=j) for c in range(3) for j in range(6)))
        expected = canonical(reference(events, p))
        stream = Stream(p)
        offset = turn = 0
        while offset < len(events):
            length = widths[turn % len(widths)]
            block = events[offset:offset + length]
            stream.feed(iter(block))
            self.assertEqual(stream.time, block[-1]["start"])
            self.assertEqual(len(stream.phases), offset + len(block))
            stream.feed([])
            offset += length
            turn += 1
        self.assertEqual(canonical(stream.finish()), expected)

    def test_time_blocks(self):
        p = profile(window=7)
        stream = Stream(p)
        events = merge(pair(start=1, gap=9), pair(1, 8), pair(2, 12))
        for t in range(30):
            stream.feed(e for e in events if e["start"] == t)
            stream.advance(t + 1)
            if t == 2:
                self.assertEqual(stream.sums["all"], [200, 20000])
        self.assertEqual(stream.finish(), reference(events, p))

    def test_backwards_watermark(self):
        stream = Stream(profile())
        stream.advance(2)
        with self.assertRaises(ValueError):
            stream.feed(pair())

    def test_closed(self):
        stream = Stream(profile())
        stream.feed(pair())
        stream.finish()
        with self.assertRaises(ValueError):
            stream.advance(9)

    @cases(aligned=(100, 200), opposed=(-100, 0), unequal=(-80, 20), partial=(20, 120))
    def group(self, x, expected):
        r = scan(merge(pair(), pair(1, x=x)), profile())
        self.assertEqual(r["peaks"]["max_return"], expected)
        self.assertEqual(r["windows"]["R"]["max_square_window"]["peak"], 4 * expected**2)
        self.assertEqual(r["windows"]["all"]["max_square_window"]["peak"], 4 * (10000 + x*x))

    @cases(first=(399, 0), equal=(400, None), above=(401, None))
    def limit(self, cap, first):
        r = scan(pair(), profile(max_abs_window=cap))
        self.assertEqual(r["windows"]["0"]["max_abs_window"]["first_bad_start"], first)

    def test_different_returns(self):
        events = merge(pair(), pair(2, x=-100))
        self.assertEqual(scan(events, profile())["peaks"]["max_return"], 100)

    def test_interior_strict_crossing(self):
        r = scan(pair(start=10, width=10), profile(window=8, max_abs_window=250))
        self.assertEqual(r["windows"]["0"]["max_abs_window"],
                         {"start": 10, "peak": 800, "first_bad_start": 5})

    def test_shifted_edge_plateau(self):
        rows = pair(start=3, width=5, gap=8)
        r = scan(rows, profile(window=4))
        self.assertEqual(r["windows"]["0"]["max_abs_window"]["start"], 3)

    def test_long_window(self):
        self.assertEqual(scan(pair(), profile(window=500))["windows"]["T"]["max_abs_window"]["peak"], 0)

    def test_sparse_horizon(self):
        events = pair(start=10**12)
        self.assertEqual(scan(events, profile(max_tick=10**13))["total_abs"], 400)

    def test_exact_squares(self):
        x = 2**54 + 1
        result = scan(pair(x=x), profile(code_limit=x))
        self.assertEqual(result["windows"]["all"]["max_square_window"]["peak"], 4*x*x)

    def test_non_event_profile(self):
        from phosphene_audit.adapters.lee import fixture
        for check in (scan, reference):
            with self.assertRaises(ValueError):
                check(pair(), fixture()["profile"])
