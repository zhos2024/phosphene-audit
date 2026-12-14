"""Slow independent oracle for small schedules. Enumerate every occupied tick
and every possible integer window. No sweep, delayed edges or shared verdict code.
"""

from .events import Violation
from .schema import Doc, Unknown, event_fields, profile


def reference(events: list[Doc], p: Doc) -> Doc:
    profile(p)
    if p["kind"] != "events":
        raise ValueError("expected event profile")
    if not events:
        raise Unknown("empty schedule")
    occupied: dict[tuple[int, int], int] = {}
    pairs: dict[int, tuple[int, int, int]] = {}
    phase_area: dict[str, int] = {}
    balance: dict[str, int] = {}
    failures: list[tuple[int, str]] = []
    previous = (-1, -1, -1, -1)
    for i, row in enumerate(events):
        names = ["start", "end", "contact", "pulse", "phase", "code", "frame", "deadline"]
        event_fields(row)
        a, b, c, n, j, x, frame, due = (row[k] for k in names)
        pulse = f"{c}.{n}"
        label = f"{pulse}.{j}"
        if str(c) not in p["groups"] or row["group"] != p["groups"][str(c)]:
            raise Violation("topology", i)
        if n < 0 or n >= 2**31 or j not in {0, 1} or a < 0 or b <= a or b > p["max_tick"]:
            raise Violation("range", i)
        if x == 0 or abs(x) > p["code_limit"]:
            raise Violation("code", i)
        if label in phase_area:
            raise Violation("duplicate", i)
        if (a, c, n, j) < previous:
            raise Violation("order", i)
        previous = a, c, n, j
        if any((c, t) in occupied for t in range(a, b)):
            raise Violation("overlap", i)
        if j == 0 and c not in pairs:
            pairs[c] = (n, a, x)
        elif j != 1 or c not in pairs or pairs[c][0] != n:
            raise Unknown("incomplete pair")
        _, origin, sign = pairs[c]
        if (not frame * p["frame_ticks"] <= origin < (frame + 1) * p["frame_ticks"]
                or due != (frame + p["deadline_frames"]) * p["frame_ticks"] or b > due):
            raise Violation("deadline", i)
        phase_area[label] = 0
        for t in range(a, b):
            occupied[c, t] = x
            phase_area[label] += x
            balance[pulse] = balance.get(pulse, 0) + x
        if j == 1:
            if (x > 0) == (sign > 0):
                raise Violation("polarity", i)
            pairs.pop(c)
            if balance[pulse]:
                failures.append((b, "balance"))
    if pairs:
        raise Unknown("unclosed pulse")

    groups = p["groups"]
    width = p["window"]
    samples: dict[str, list[list[int]]] = {
        name: [] for name in {*groups, *groups.values(), "all"}
    }
    peaks = {"max_total": 0, "max_return": 0, "max_active": 0, "code_limit": 0}
    length = max(width, max(e["end"] for e in events))
    for tick in range(length):
        values = {k: occupied.get((int(k), tick), 0) for k in groups}
        for k, value in values.items():
            samples[k].append([value])
        returns = []
        for name in set(groups.values()):
            current = sum(value for k, value in values.items() if groups[k] == name)
            returns.append(abs(current))
            samples[name].append([current])
        samples["all"].append(list(values.values()))
        readings = {"max_total": sum(map(abs, values.values())), "max_return": max(returns),
                    "max_active": sum(v != 0 for v in values.values()),
                    "code_limit": max(map(abs, values.values()))}
        for rule, reading in readings.items():
            if reading > p[rule]:
                failures.append((tick, rule))
            peaks[rule] = max(peaks[rule], reading)

    windows: Doc = {}
    for name, rows in samples.items():
        windows[name] = {}
        for power, rule in enumerate(("max_abs_window", "max_square_window"), 1):
            totals = [sum(abs(x) ** power for row in rows[s:s + width] for x in row)
                      for s in range(length - width + 1)]
            peak = max(totals)
            bad = next((i for i, total in enumerate(totals) if total > p[rule]), None)
            if bad is not None:
                failures.append((bad + width, f"{rule}.{name}"))
            windows[name][rule] = {"peak": peak, "start": totals.index(peak), "first_bad_start": bad}
    rules = {key: "PASS" for key in [*peaks, "balance", "max_abs_window", "max_square_window"]}
    for _, rule in failures:
        rules[rule.partition(".")[0]] = "FAIL"
    return {"status": "FAIL" if failures else "PASS", "peaks": peaks, "rules": rules,
                "first": list(min(failures)) if failures else None, "windows": windows,
                "phase_code_ticks": phase_area, "pulse_residual": balance,
                "total_abs": sum(abs(x) for x in occupied.values()),
                "max_phase": max(abs(x) for x in phase_area.values())}
