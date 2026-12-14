"""Compare the Lee reduction in its stored dtype with exact rational arithmetic."""

from fractions import Fraction
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .schema import Doc, Unknown, number, ratio, require

THRESHOLD = Fraction(1, 10**12)


def _stored(value: Any) -> Fraction:
    """Convert Python or NumPy scalars without passing integers through binary64."""
    return Fraction(number(value.item() if isinstance(value, np.generic) else value))


def exact(amp: NDArray[Any], f_hz: float, pw_s: float, p: Doc) -> Doc:
    f, w = _stored(f_hz), _stored(pw_s)
    values = [_stored(x) for x in amp.flat if x]
    duty = f * w
    q = duty * sum(values, Fraction())
    k = sum(x > THRESHOLD for x in values)
    q_max, duty_max = ratio(p["q_max"]), ratio(p["duty_max"])
    excess = {
        "charge": max(Fraction(), q - q_max),
        "duty": max(Fraction(), duty - duty_max),
        "active": max(0, k - p["k"]),
        "amplitude": max([Fraction(), *(max(-x, x - 1) for x in values)]),
        "frequency_Hz": max(Fraction(), 10 - f, f - 60),
        "width_s": max(Fraction(), Fraction(0.00005) - w, w - Fraction(0.0005)),
    }
    rules = {"active": not excess["active"], "charge": not excess["charge"],
             "duty": not excess["duty"],
             "bounds": not any(excess[x] for x in ("amplitude", "frequency_Hz", "width_s"))}
    return {"q": str(q), "duty": str(duty), "active": k, "rules": rules,
                "violation": not all(rules.values()), "binary_limit_ok": q <= Fraction(float(q_max)),
                "excess": {key: str(value) for key, value in excess.items()}}


def original(amp: NDArray[Any], f_hz: float, pw_s: float, p: Doc) -> Doc:
    """Replicate the three upstream tests, including their severity denominators."""
    if any(isinstance(v, int) and (v.bit_length() > 1024 or v != float(v)) for v in (f_hz, pw_s)):
        raise Unknown("Lee scalar outside binary64 precision")
    f_hz, pw_s = float(f_hz), float(pw_s)
    with np.errstate(over="raise", invalid="raise"):
        q = float(amp.sum() * f_hz * pw_s)
    duty = f_hz * pw_s
    require(bool(np.isfinite(duty) and np.isfinite(q)))
    count = int(np.count_nonzero(amp > 1e-12))
    limits = [float(ratio(p["q_max"])), float(ratio(p["duty_max"])), p["k"]]
    severity = [max(0.0, (value - limit) / (limit + 1e-12))
                for value, limit in zip([q, duty, count], limits, strict=True)]
    return {"q_total": q, "duty": duty, "active": count, "severity": max(severity),
                "sev_charge": severity[0], "sev_duty": severity[1], "sev_sparsity": severity[2],
                "violation": int(max(severity) > 0)}


def classify(raw: Doc, ref: Doc, amp: NDArray[Any], k: int) -> list[str]:
    labels = []
    if raw["violation"] and not ref["violation"]:
        labels.append("float_fp")
    if not raw["violation"] and ref["violation"]:
        labels.append("false_negative")
    if ref["active"] > k:
        ordered = np.sort(amp, axis=None)[::-1]
        labels.append("K_tie" if k and ordered[k - 1] == ordered[k] else "K_other")
    return labels
