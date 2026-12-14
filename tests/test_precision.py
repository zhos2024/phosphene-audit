import json
from fractions import Fraction
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from helpers import Sandbox, cases, profile
from test_adapters import structured

from phosphene_audit import numeric, report
from phosphene_audit.adapters import lee
from phosphene_audit.adapters import pulse2percept as bridge
from phosphene_audit.events import Violation, ticks
from phosphene_audit.ledger import scan
from phosphene_audit.schema import Unknown, canonical, decimal_ratio, read

N = 2**53


def layout_case():
    rng = np.random.default_rng(3)
    x = np.zeros(256, dtype=np.float32)
    x[rng.choice(256, 40, replace=False)] = rng.random(40)
    return np.asfortranarray((x * (1.5 / x.sum())).reshape(16, 16))


def encode(x):
    return lee.parameters(SimpleNamespace(amp=x, f_hz=20.0, pw_s=0.0005), "layout")


class Layout(Sandbox):
    def test_fortran_false_positive(self):
        x = layout_case()
        self.assertEqual(np.count_nonzero(x), 40)
        data = encode(x)
        self.assertNotEqual(data, encode(x.copy(order="C")))
        self.assertEqual(report.run(data, self.p, True, self.root), "PASS")
        run = report.load_run(self.root)
        self.assertEqual(run["original"]["q_total"], 0.015000000596046448)
        self.assertEqual(run["original"]["violation"], 1)
        self.assertLess(Fraction(run["exact"]["q"]), Fraction(3, 200))
        self.assertEqual(run["classes"], ["float_fp"])
        self.assertEqual(run["output"], data)
        self.assertEqual(read(self.root / "witness.json")["body"]["criterion"], "original")

    def test_c_order_control(self):
        x = layout_case()
        c = lee.assess(encode(x.copy()), self.p)
        self.assertEqual(c["original"]["q_total"], 0.014999999664723873)
        self.assertEqual(c["classes"], [])
        self.assertEqual(c["reference"], lee.assess(encode(x), self.p)["reference"])

    def test_transpose_contact_order(self):
        x = np.arange(48, dtype=np.float64).reshape(6, 8).T / 64
        data = json.loads(canonical(encode(x)))
        self.assertEqual((data["order"], data["shape"]), ("F", [8, 6]))
        result = lee.assess(data, self.p, True)
        self.assertEqual(result["original"], numeric.original(x, 20., .0005, self.p))
        self.assertEqual(result["output"]["amp"], np.where(x < 8/64, 0, x).ravel().tolist())
        self.assertFalse(lee.assess(result["output"], self.p, True)["repair"]["changed"])

    def test_contiguous_slice(self):
        x = layout_case()[:, 2:10]
        self.assertEqual(lee.assess(encode(x), self.p)["original"],
                         numeric.original(x, 20., .0005, self.p))

    @cases(strided=(layout_case()[::2],), reversed=(layout_case()[::-1],),
           broadcast=(np.broadcast_to(np.ones(4), (2, 4)),),
           misaligned=(np.ndarray(4, dtype="f", buffer=bytearray(17), offset=1),))
    def unsupported(self, x):
        with self.assertRaises(Unknown):
            encode(x)

    @cases(bad_size=({"shape": [255]}, ValueError), bool_axis=({"shape": [True, 256]}, ValueError),
           order=({"order": "K"}, Unknown), scalar=({"shape": []}, ValueError),
           lossy_frequency=({"f_hz": N + 1}, Unknown))
    def malformed(self, changes, exc):
        with self.assertRaises(exc):
            lee.assess({**encode(layout_case()), **changes}, self.p)

    def test_ambiguous_json_decimal(self):
        path = self.root / "ir"
        path.write_bytes(b'{"amp_uA":9007199254740993.0}')
        with self.assertRaisesRegex(ValueError, "lossy"):
            read(path)

    @cases(single=("float32", 2**24+1), double=("float64", N+1))
    def integer_amplitude(self, dtype, value):
        with self.assertRaisesRegex(Unknown, "precision"):
            lee.assess({**self.data, "dtype": dtype, "amp": [value]}, self.p)


class Precision(TestCase):
    @cases(below=(N - 1,), exact=(N,), above=(N + 1,), huge=(10**400,))
    def code(self, value):
        p = profile(code_limit=N, max_total=N, max_return=N, max_abs_window=4*N,
                    max_square_window=4*N*N)
        rows = bridge.decode(structured(amp_uA=value), p)
        self.assertEqual(rows[0]["code"], -value)
        if value > N:
            with self.assertRaisesRegex(Violation, "code"):
                scan(rows, p)
        else:
            self.assertEqual(scan(rows, p)["status"], "PASS")

    def test_single_unit_excess(self):
        p = profile(code_limit=N+1, max_total=N, max_return=N+1,
                    max_abs_window=4*(N+1), max_square_window=4*(N+1)**2)
        result = scan(bridge.decode(structured(amp_uA=N+1), p), p)
        self.assertEqual(result["first"], [4, "max_total"])

    def test_noninteger_code(self):
        with self.assertRaisesRegex(Unknown, "amplitude"):
            bridge.decode(structured(amp_uA=N+1), profile(code_uA=N))

    def test_integer_frequency_off_grid(self):
        step = f"1/{N}"
        ir = {**structured(freq_Hz=N+1), "tick_ms": step}
        with self.assertRaisesRegex(Unknown, "timing"):
            bridge.decode(ir, profile(tick_ms=step))

    @cases(width=("phase_ms",), delay=("delay_ms",), gap=("gap_ms",), end=("duration_ms",))
    def timing(self, field):
        ir = {**structured(phase_ms=2, delay_ms=0, gap_ms=0, freq_Hz=1e-15,
                           duration_ms=4*N, count=1), "tick_ms": "2"}
        p = profile(tick_ms="2", max_tick=2*N)
        ir["channels"][0][field] = N
        self.assertEqual(len(bridge.decode(ir, p)), 2)
        ir["channels"][0][field] = N + 1
        with self.assertRaisesRegex(Unknown, "timing"):
            bridge.decode(ir, p)

    def test_huge_exact_clock(self):
        self.assertEqual(ticks(N+1, Fraction(1, 4)), 4*(N+1))
        with self.assertRaises(Unknown):
            ticks(N+1, 2)
        with self.assertRaises(ValueError):
            ticks(N+1, 2.0)

    def test_decimal_and_binary_contracts(self):
        self.assertEqual(decimal_ratio(0.1), Fraction(1, 10))
        result = numeric.exact(np.array([0.1]), N+1, 1, lee.fixture()["profile"])
        self.assertEqual(Fraction(result["q"]), Fraction(0.1)*(N+1))

    def test_integer_object_array(self):
        x = np.array([2**100+1], dtype=object)
        result = numeric.exact(x, np.int64(N+1), 1, lee.fixture()["profile"])
        self.assertEqual(Fraction(result["q"]), (2**100+1)*(N+1))

    def test_exact_geometry(self):
        self.assertEqual(bridge._area(np.uint64(N+1)), (N+1)**2)
        self.assertEqual(bridge._area(0.5), 0.25)
        with self.assertRaises(Unknown):
            bridge._area(1.0000000000000002)

    def test_structured_integer_extraction(self):
        class Train:
            unit, time_unit = "uA", "ms"
            amp, freq, phase_dur, stim_dur = np.uint64(N+1), 50, .5, 40
            interphase_dur, delay_dur, n_pulses, cathodic_first = .25, 1, 2, True

            def __init__(self, freq=50, amp=None, width=.5, **kwargs):
                if amp is not None:
                    self.amp = float(amp)

        class Disk:
            radius = N+1

        class Implant:
            electrode_names = ("A",)

            def __getitem__(self, label):
                return Disk()

            def prepare_stim(self, sources):
                return SimpleNamespace(unit="uA", time_unit="ms", _structured_sources=sources.items)

        api = SimpleNamespace(stimuli=SimpleNamespace(BiphasicPulseTrain=Train),
                              implants=SimpleNamespace(DiskElectrode=Disk),
                              units=SimpleNamespace(uA="uA", ms="ms"))
        stim = SimpleNamespace(unit="uA", time_unit="ms", _structured_sources=lambda: [("A", Train())])
        with patch.object(bridge, "library", return_value=api):
            ir = bridge.extract(Implant(), stim, profile())
            self.assertEqual(ir["channels"][0]["area_pi_um2"], (N+1)**2)
            self.assertEqual(bridge.decode(ir, profile())[0]["code"], -(N+1))
            with self.assertRaisesRegex(Unknown, "changed nominal"):
                bridge.rebuild(Implant(), ir, profile())
            ir["channels"][0]["area_pi_um2"] -= 1
            with self.assertRaisesRegex(Unknown, "area"):
                bridge.rebuild(Implant(), ir, profile())
            Train.n_pulses = 2.5
            with self.assertRaises(ValueError):
                bridge.extract(Implant(), stim, profile())

    def test_waveform_changed_on_rebuild(self):
        stim = SimpleNamespace(data=np.array([1.0]))
        implant = SimpleNamespace(prepare_stim=lambda _: stim)
        changed = SimpleNamespace(data=np.array([1.1]))
        with (
            patch.object(bridge, "extract", return_value=structured()),
            patch.object(bridge, "rebuild", return_value=changed),
            self.assertRaisesRegex(Unknown, "round trip"),
        ):
            bridge.roundtrip(implant, {}, profile())
