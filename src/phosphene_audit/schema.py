"""The JSON boundary. Only named, versioned contracts are accepted."""

import hashlib
import json
import math
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

Doc = dict[str, Any]


class Unknown(Exception):
    """Required evidence is unavailable or the contract is unsupported."""


def require(condition: bool, message: str = "invalid input") -> None:
    if not condition:
        raise ValueError(message)


def fields(obj: Doc, names: str, optional: str = "") -> None:
    require(isinstance(obj, dict), "expected object")
    needed = set(names.split())
    missing = sorted(k for k in needed if obj.get(k) is None)
    if missing:
        raise Unknown("missing required fields " + ", ".join(missing))
    require(not set(obj).difference(needed, optional.split()), "unexpected field")


def integer(value: Any, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("expected integer in range")
    return value


def number(value: Any) -> int | float:
    if type(value) is int:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise ValueError("expected finite number")


def decimal_ratio(value: Any) -> Fraction:
    """StimIR quantities use decimal units. Keep integer tokens exact."""
    x = number(value)
    return Fraction(x) if isinstance(x, int) else Fraction(str(x))


def _parse_float(text: str) -> float:
    x = float(text)
    require(math.isfinite(x) and Decimal(str(x)) == Decimal(text), "lossy JSON number")
    return x


def ratio(value: Any) -> Fraction:
    require(isinstance(value, str) and bool(re.fullmatch(r"\d+(?:/[1-9]\d*|\.\d+)?", value)))
    result = Fraction(value)
    require(result > 0)
    return result


def token(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", value):
        raise ValueError("use a pseudonymous identifier")
    return value


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def _object(pairs: list[tuple[str, Any]]) -> Doc:
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def read(path: Path) -> Doc:
    obj = json.loads(path.read_bytes(), object_pairs_hook=_object, parse_float=_parse_float)
    require(isinstance(obj, dict), "expected object")
    canonical(obj)  # Also reject nonfinite literals and overflowing JSON numbers.
    return cast(Doc, obj)


def profile(p: Doc) -> None:
    require(isinstance(p, dict))
    if type(p.get("version")) is not int or p["version"] != 1:
        raise Unknown("unsupported profile version")
    if p.get("kind") == "lee":
        fields(p, "version kind amp_unit frequency_unit width_unit k q_max duty_max seed")
        if (p["amp_unit"], p["frequency_unit"], p["width_unit"]) != ("normalized", "Hz", "s"):
            raise Unknown("unsupported parameter units")
        integer(p["k"])
        integer(p["seed"])
        ratio(p["q_max"])
        ratio(p["duty_max"])
        return
    if p.get("kind") != "events":
        raise Unknown("unsupported profile")
    limits = "max_active max_total max_return max_abs_window max_square_window"
    fields(p, "version kind tick_ms code_uA groups frame_ticks deadline_frames window "
           "max_tick code_limit interval " + limits)
    if p["interval"] != "[start,end)":
        raise Unknown("unsupported interval")
    ratio(p["tick_ms"])
    for key in ["code_uA", "frame_ticks", "deadline_frames", "window", "max_tick", "code_limit"]:
        integer(p[key], 1)
    for key in limits.split():
        integer(p[key])
    groups = p["groups"]
    require(isinstance(groups, dict) and bool(groups))
    for contact, group in groups.items():
        require(isinstance(contact, str) and str(integer(int(contact))) == contact)
        require(token(group) != "all" and not group.isdecimal())


def event_fields(event: Doc) -> None:
    fields(event, "contact pulse phase start end code frame deadline group")
    token(event["group"])
    for key in event.keys() - {"group"}:
        require(type(event[key]) is int, "noninteger event")


def record(data: Doc, p: Doc) -> Doc:
    """Strip optional source provenance before any persistent serialization."""
    profile(p)
    require(isinstance(data, dict))
    if type(data.get("version")) is not int or data["version"] != 1 or data.get("kind") != p["kind"]:
        raise Unknown("unsupported record or profile mismatch")
    keys = "version id kind "
    if p["kind"] == "lee":
        fields(data, keys + "amp f_hz pw_s dtype", "source shape order")
        if data["dtype"] not in ("float32", "float64"):
            raise Unknown("unsupported amplitude dtype")
        require(isinstance(data["amp"], list) and bool(data["amp"]))
        if "shape" in data or "order" in data:
            shape = data.get("shape", [])
            if data.get("order") not in ("C", "F"):
                raise Unknown("unsupported amplitude layout")
            require(isinstance(shape, list) and 1 <= len(shape) <= 64)
            size = math.prod(integer(n, 1) for n in shape)
            require(size == len(data["amp"]))
        for x in [*data["amp"], data["f_hz"], data["pw_s"]]:
            number(x)
    else:
        fields(data, keys + "events", "source")
        require(isinstance(data["events"], list))
        for event in data["events"]:
            event_fields(event)
    token(data["id"])
    return {k: v for k, v in data.items() if k != "source"}
