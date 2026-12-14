"""Stable support projection. The priority key never depends on the input values."""

import hashlib
from fractions import Fraction
from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .numeric import THRESHOLD
from .schema import Doc, integer, require


@lru_cache(maxsize=16)
def priority(n: int, seed: int) -> tuple[int, ...]:
    return tuple(sorted(range(n), key=lambda i: hashlib.sha256(f"{seed}/{i}".encode()).digest()))


def project(amp: NDArray[Any], k: int, seed: int) -> tuple[NDArray[Any], Doc]:
    integer(k)
    integer(seed)
    require(amp.dtype.kind == "f" and bool(np.all(np.isfinite(amp))))
    flat = amp.ravel()
    active = [i for i in priority(flat.size, seed) if Fraction(float(flat[i])) > THRESHOLD]
    active.sort(key=lambda i: -float(flat[i]))
    removed = active[k:]
    result = amp.copy()
    result.flat[removed] = 0
    loss = sum((Fraction(float(flat[i])) for i in removed), Fraction())
    return result, {"indices": removed, "removed": len(removed), "l1": str(loss),
                    "changed": bool(removed), "seed": seed}
