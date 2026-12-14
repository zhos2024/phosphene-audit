"""Parameter-only adapter. Image decoding and upstream code stay outside the package."""

from importlib.resources import files
from pathlib import Path
from typing import Any

import numpy as np

from ..numeric import classify, exact, original
from ..projection import project
from ..schema import Doc, Unknown, read, record, require


def fixture(name: str = "lee-tie") -> Doc:
    require(name in ("lee-tie", "shared-return"))
    return read(Path(str(files("phosphene_audit") / "fixtures" / (name + ".json"))))


def parameters(stimulus: Any, identifier: str) -> Doc:
    amp = np.asarray(stimulus.amp)
    if not amp.flags.aligned or not (amp.flags.c_contiguous or amp.flags.f_contiguous):
        raise Unknown("unsupported amplitude strides or alignment")
    return {"version": 1, "kind": "lee", "id": identifier, "amp": amp.ravel().tolist(),
            "shape": list(amp.shape), "order": "C" if amp.flags.c_contiguous else "F",
            "dtype": str(amp.dtype), "f_hz": stimulus.f_hz, "pw_s": stimulus.pw_s}


def assess(data: Doc, p: Doc, repair: bool = False) -> Doc:
    data = record(data, p)
    with np.errstate(over="raise", invalid="raise"):
        x = np.asarray(data["amp"], dtype=data["dtype"])
    if any(type(v) is int and v != stored.item()
           for v, stored in zip(data["amp"], x, strict=True)):
        raise Unknown("integer amplitude outside declared precision")
    # Contact indices always use C order. Restore physical order before summing.
    x = x.reshape(data.get("shape", x.shape))
    if data.get("order") == "F":
        x = np.asfortranarray(x)
    f, w = data["f_hz"], data["pw_s"]
    raw, ref = original(x, f, w, p), exact(x, f, w, p)
    tags = classify(raw, ref, x, p["k"])
    fixed, cost = project(x, p["k"], p["seed"]) if repair else (x, None)
    after = exact(fixed, f, w, p)
    return {"original": raw, "reference": ref, "after": after, "classes": tags,
                "repair": cost, "output": {**data, "amp": fixed.ravel().tolist()},
                "phase_audit": "UNSUPPORTED"}
