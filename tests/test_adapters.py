import importlib.util
from types import SimpleNamespace
from unittest import TestCase, skipIf, skipUnless

import numpy as np
from helpers import cases, profile

from phosphene_audit.adapters import lee
from phosphene_audit.adapters import pulse2percept as bridge
from phosphene_audit.schema import Unknown

INSTALLED = importlib.util.find_spec("pulse2percept") is not None


def structured(**updates):
    ch = {"contact": 1, "return_group": "R", "area_pi_um2": 400, "amp_uA": 40, "freq_Hz": 50,
              "phase_ms": .5, "gap_ms": .25, "delay_ms": 1, "count": 2, "duration_ms": 40, "cathodic_first": True}
    return {"schema": "StimIR-1", "tick_ms": "1/4", "channels": [{**ch, **updates}],
                "topology": bridge.TOPOLOGY, "area_definition": bridge.AREA}


class Portable(TestCase):
    @cases(**{k: (k,) for k in bridge.CHANNEL.split()})
    def missing(self, k):
        ir = structured()
        del ir["channels"][0][k]
        with self.assertRaises(Unknown):
            bridge.decode(ir, profile())

    @cases(area=("area_pi_um2", 0, ValueError), count=("count", True, ValueError),
           polarity=("cathodic_first", 1, ValueError), truncated=("duration_ms", 21, ValueError),
           wrong_group=("return_group", "T", Unknown), amplitude=("amp_uA", 1.5, Unknown),
           grid=("phase_ms", .31, Unknown), zero=("freq_Hz", 0, ValueError),
           period=("freq_Hz", 33, Unknown), overlap=("freq_Hz", 1000, ValueError))
    def bad_train(self, k, value, exc):
        with self.assertRaises(exc):
            bridge.decode(structured(**{k: value}), profile())

    @cases(clock=("tick_ms", "1/8"), empty=("channels", []), schema=("schema", "raw"),
           topology=("topology", "unknown"), area=("area_definition", "unknown"))
    def ir(self, key, value):
        with self.assertRaises(Unknown):
            bridge.decode({**structured(), key: value}, profile())

    def test_duplicate(self):
        ir = structured()
        ir["channels"] *= 2
        with self.assertRaises(ValueError):
            bridge.decode(ir, profile())

    def test_delay_and_code_scale(self):
        rows = bridge.decode(structured(cathodic_first=False), profile(code_uA=2))
        self.assertEqual([r["start"] for r in rows], [4, 7, 84, 87])
        self.assertEqual([r["code"] for r in rows], [20, -20, 20, -20])

    def test_lee_parameter_order(self):
        stim = SimpleNamespace(amp=np.eye(2, dtype="f"), f_hz=10, pw_s=.0001)
        data = lee.parameters(stim, "grid")
        self.assertEqual(data["amp"], [1, 0, 0, 1])
        self.assertEqual(data["dtype"], "float32")

    def test_lee_no_event_inference(self):
        d = lee.fixture()
        self.assertEqual(lee.assess(d["input"], d["profile"])["phase_audit"], "UNSUPPORTED")

    def test_offline_fixture(self):
        d = lee.fixture()
        r = lee.assess(d["input"], d["profile"], True)
        self.assertTrue(r["original"]["violation"])
        self.assertEqual(r["after"]["active"], 40)
        self.assertFalse(r["after"]["violation"])

    @skipIf(INSTALLED, "requires a core-only environment")
    def test_missing_dependency(self):
        with self.assertRaisesRegex(Unknown, "0.11.0"):
            bridge.library()


@skipUnless(INSTALLED, "install the p2p extra")
class Integration(TestCase):
    def setUp(self):
        self.api = bridge.library()
        self.grid = self.api.implants.GridImplant(
            (1, 2), 1000, electrode_type=self.api.implants.DiskElectrode,
            radius=260, safe_mode=True, max_current=220)
        self.sources = {"A2": self.api.stimuli.BiphasicPulseTrain(
            50, 80, .5, interphase_dur=.25, delay_dur=.5, n_pulses=2,
            stim_dur=40, electrode="A2")}

    def test_grid(self):
        r = bridge.roundtrip(self.grid, self.sources, profile())
        self.assertEqual(r["peak_uA"], 80)
        self.assertEqual([e["start"] for e in r["events"]], [2, 5, 82, 85])
        self.assertEqual(r["ir"]["channels"][0]["contact"], 1)

    @cases(same=(False, 200, "FAIL"), opposite=(True, 0, "PASS"))
    def implant(self, opposed, peak, status):
        result = bridge.shared_return(opposed)
        self.assertEqual(result["peak_uA"], 200)
        self.assertTrue(result["balanced"])
        self.assertEqual(result["audit"]["peaks"]["max_return"], peak)
        self.assertEqual(result["audit"]["status"], status)

    def test_implicit_count(self):
        sources = {"A1": self.api.stimuli.BiphasicPulseTrain(
            50, 60, .5, stim_dur=25, electrode="A1")}
        r = bridge.roundtrip(self.grid, sources, profile())
        self.assertEqual(r["ir"]["channels"][0]["count"], 2)
        self.assertEqual(r["events"][-1]["end"], 84)

    def test_real_rejection(self):
        with self.assertRaisesRegex(ValueError, "199"):
            bridge.shared_return(False, 199)

    def test_waveform_only(self):
        stim = self.grid.prepare_stim(self.sources)
        raw = self.api.stimuli.Stimulus(stim.data, time=stim.time)
        with self.assertRaises(Unknown):
            bridge.extract(self.grid, raw, profile())

    def test_point_source(self):
        grid = self.api.implants.GridImplant((1, 2), 1000)
        with self.assertRaises(Unknown):
            bridge.extract(grid, grid.prepare_stim(self.sources), profile())

    def test_mismatched_disk(self):
        with self.assertRaises(Unknown):
            bridge.rebuild(self.grid, structured(), profile())

    def test_missing_contact(self):
        with self.assertRaises(Unknown):
            bridge.rebuild(self.grid, structured(contact=2, return_group="T"), profile())
