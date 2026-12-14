"""Bridge the structured 0.11.0 API to nominal rectangular integer phases."""

from typing import Any

import numpy as np

from ..events import ticks
from ..ledger import scan
from ..schema import Doc, Unknown, decimal_ratio, fields, integer, number, profile, ratio, require
from .lee import fixture

CHANNEL = ("contact return_group area_pi_um2 amp_uA freq_Hz phase_ms gap_ms delay_ms "
           "count duration_ms cathodic_first")
TOPOLOGY = "synthetic shared ideal return"
AREA = "geometric disk, coefficient times pi"


def library() -> Any:
    try:
        import pulse2percept as p2p
    except ImportError as exc:
        raise Unknown("install phosphene-audit[p2p] for pulse2percept==0.11.0") from exc
    if p2p.__version__ != "0.11.0":
        raise Unknown("requires pulse2percept==0.11.0")
    return p2p


def decode(ir: Doc, p: Doc) -> list[Doc]:
    """Reject incomplete, truncated and nonrepresentable trains without rounding."""
    profile(p)
    fields(ir, "schema tick_ms channels topology area_definition")
    if (p["kind"] != "events" or ir["schema"] != "StimIR-1" or ir["topology"] != TOPOLOGY
            or ir["area_definition"] != AREA or ratio(ir["tick_ms"]) != ratio(p["tick_ms"])):
        raise Unknown("unsupported StimIR contract")
    step = ratio(p["tick_ms"])
    require(isinstance(ir["channels"], list))
    if not ir["channels"]:
        raise Unknown("missing channels")
    result: list[Doc] = []
    seen: set[int] = set()
    for ch in ir["channels"]:
        fields(ch, CHANNEL)
        contact = integer(ch["contact"])
        require(contact not in seen)
        seen.add(contact)
        if p["groups"].get(str(contact)) != ch["return_group"]:
            raise Unknown("undeclared return")
        require(decimal_ratio(ch["area_pi_um2"]) > 0 and type(ch["cathodic_first"]) is bool)
        count = integer(ch["count"], 1)
        frequency = decimal_ratio(ch["freq_Hz"])
        amplitude = decimal_ratio(ch["amp_uA"]) / p["code_uA"]
        require(frequency > 0 and amplitude > 0)
        if amplitude.denominator != 1:
            raise Unknown("amplitude off code grid")
        width, gap, delay, duration = [
            ticks(decimal_ratio(ch[k]), step)
            for k in ("phase_ms", "gap_ms", "delay_ms", "duration_ms")
        ]
        period = ticks(1000 / frequency, step)
        require(width > 0 and period >= delay + gap + 2 * width)
        require((count - 1) * period + delay + 2 * width + gap <= duration <= p["max_tick"])
        signed = int(amplitude) * (-1 if ch["cathodic_first"] else 1)
        for pulse in range(count):
            start = pulse * period + delay
            frame = start // p["frame_ticks"]
            for phase, code in enumerate((signed, -signed)):
                edge = start + phase * (width + gap)
                result.append({"contact": contact, "group": ch["return_group"], "pulse": pulse,
                                   "phase": phase, "start": edge, "end": edge + width, "frame": frame,
                                   "deadline": (frame + p["deadline_frames"]) * p["frame_ticks"],
                                   "code": code})
    return sorted(result, key=lambda e: (e["start"], e["contact"], e["pulse"], e["phase"]))


def _scalar(value: Any) -> int | float:
    return number(value.item() if isinstance(value, np.generic) else value)


def _area(radius: Any) -> int | float:
    r = decimal_ratio(_scalar(radius))
    require(r > 0)
    area = r * r
    if area.denominator == 1:
        return area.numerator
    value = float(area)
    if decimal_ratio(value) != area:
        raise Unknown("disk area cannot be represented exactly")
    return value


def extract(implant: Any, stim: Any, p: Doc) -> Doc:
    """Map an implant's ordered electrode names to zero-based contact indices."""
    api = library()
    profile(p)
    sources = stim._structured_sources()
    if not sources or stim.unit != api.units.uA or stim.time_unit != api.units.ms:
        raise Unknown("structured current trains with ms clocks required")
    names = list(implant.electrode_names)
    channels = []
    for label, train in sources:
        if (type(train) is not api.stimuli.BiphasicPulseTrain or label not in names
                or train.unit != api.units.uA or train.time_unit != api.units.ms):
            raise Unknown("unsupported structured channel")
        c = names.index(label)
        disk = implant[label]
        if not isinstance(disk, api.implants.DiskElectrode) or str(c) not in p["groups"]:
            raise Unknown("disk area and return assignment required")
        channels.append({"contact": c, "return_group": p["groups"][str(c)],
                         "area_pi_um2": _area(disk.radius), "amp_uA": _scalar(train.amp),
                         "freq_Hz": _scalar(train.freq), "count": integer(_scalar(train.n_pulses), 1),
                         "duration_ms": _scalar(train.stim_dur), "phase_ms": _scalar(train.phase_dur),
                         "gap_ms": _scalar(train.interphase_dur), "delay_ms": _scalar(train.delay_dur),
                         "cathodic_first": train.cathodic_first})
    ir = {"schema": "StimIR-1", "topology": TOPOLOGY, "area_definition": AREA,
              "channels": channels, "tick_ms": p["tick_ms"]}
    decode(ir, p)
    return ir


def rebuild(implant: Any, ir: Doc, p: Doc) -> Any:
    decode(ir, p)
    api = library()
    sources = {}
    for ch in ir["channels"]:
        c = ch["contact"]
        if c >= len(implant.electrode_names):
            raise Unknown("contact unavailable")
        label = implant.electrode_names[c]
        disk = implant[label]
        if (not isinstance(disk, api.implants.DiskElectrode)
                or _area(disk.radius) != ch["area_pi_um2"]):
            raise Unknown("area mismatch")
        # With implicit count, the upstream train may fit a final complete
        # pulse in a fractional period, which its explicit-count API rejects.
        periods = decimal_ratio(ch["freq_Hz"]) * decimal_ratio(ch["duration_ms"]) / 1000
        count = ch["count"] if ch["count"] <= periods else None
        sources[label] = api.stimuli.BiphasicPulseTrain(
            ch["freq_Hz"], ch["amp_uA"], ch["phase_ms"], interphase_dur=ch["gap_ms"],
            delay_dur=ch["delay_ms"], n_pulses=count, stim_dur=ch["duration_ms"],
            cathodic_first=ch["cathodic_first"], electrode=label)
    rebuilt = implant.prepare_stim(sources)
    if extract(implant, rebuilt, p) != ir:
        raise Unknown("upstream changed nominal parameters")
    return rebuilt


def roundtrip(implant: Any, sources: Any, p: Doc) -> Doc:
    stim = implant.prepare_stim(sources)
    ir = extract(implant, stim, p)
    again = rebuild(implant, ir, p)
    if (not all(np.array_equal(getattr(stim, k), getattr(again, k))
                for k in ("data", "time", "electrodes")) or ir != extract(implant, again, p)):
        raise Unknown("structured round trip lost information")
    events = decode(ir, p)
    return {"ir": ir, "events": events, "audit": scan(events, p),
                "balanced": bool(stim.is_charge_balanced),
                "peak_uA": float(np.abs(stim.data).sum(axis=0).max())}


def shared_return(opposed: bool, limit: int = 220) -> Doc:
    api = library()
    electrodes = api.implants.ElectrodeArray(
        [api.implants.DiskElectrode(c * 1000, 0, 0, 260) for c in range(2)])
    implant = api.implants.Implant(electrodes, safe_mode=True, max_current=limit)
    sources = {c: api.stimuli.BiphasicPulseTrain(
        100, 100, 0.5, stim_dur=40, n_pulses=4, cathodic_first=(c == 0 or not opposed),
        electrode=c) for c in range(2)}
    return roundtrip(implant, sources, fixture("shared-return"))
