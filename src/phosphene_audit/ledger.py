"""One-pass sweep with delayed rate changes for exact trailing windows."""

import heapq
from collections import deque
from collections.abc import Iterable

from .events import Schedule, identity
from .schema import Doc, event_fields, integer, profile

Rates = dict[str, tuple[int, int]]
WINDOWS = ("max_abs_window", "max_square_window")


class Stream:
    """Feed sorted phases once. No tick raster or final rescan is needed."""

    def __init__(self, p: Doc):
        profile(p)
        if p["kind"] != "events":
            raise ValueError("expected event profile")
        self.p = {**p, "groups": p["groups"].copy()}
        self.schedule = Schedule(self.p)
        self.width: int = p["window"]
        self.time = 0
        self.closed = False
        self.active: dict[int, Doc] = {}
        self.ends: list[tuple[int, int]] = []
        self.phases: dict[str, int] = {}
        self.residual: dict[str, int] = {}
        self.failure: dict[str, int] = {}
        self.window_failures: dict[str, int] = {}
        self.peaks = {"code_limit": 0, "max_active": 0, "max_total": 0, "max_return": 0}
        self.groups = set(p["groups"].values())
        scopes = sorted({"all", *p["groups"], *self.groups})
        self.windows: Doc = {
            scope: {key: {"peak": 0, "start": 0, "first_bad_start": None} for key in WINDOWS}
            for scope in scopes
        }
        self.sums = {scope: [0, 0] for scope in scopes}
        self.lag: Rates = dict.fromkeys(scopes, (0, 0))
        self.history: deque[tuple[int, Rates]] = deque()

    def _sample(self) -> Rates:
        currents = {c: e["code"] for c, e in self.active.items()}
        net = dict.fromkeys(self.groups, 0)
        rates: Rates = dict.fromkeys(self.windows, (0, 0))
        total = square = largest = 0
        for c, x in currents.items():
            net[self.active[c]["group"]] += x
            rates[str(c)] = (abs(x), x * x)
            largest = max(largest, abs(x))
            total += abs(x)
            square += x * x
        for group, x in net.items():
            rates[group] = (abs(x), x * x)
        rates["all"] = (total, square)
        for key, value in (("max_active", len(currents)), ("max_total", total),
                           ("max_return", max(map(abs, net.values()))), ("code_limit", largest)):
            self.peaks[key] = max(self.peaks[key], value)
            if value > self.p[key]:
                self.failure.setdefault(key, self.time)
        return rates

    def _integrate(self, rates: Rates, end: int) -> None:
        # Between consecutive original and shifted edges the window is affine.
        # Find the first strict breach inside a rising segment by integer division.
        for scope, pair in rates.items():
            for j, key in enumerate(WINDOWS):
                slope = pair[j] - self.lag[scope][j]
                old = self.sums[scope][j]
                value = old + (end - self.time) * slope
                self.sums[scope][j] = value
                if end < self.width:
                    continue
                stat = self.windows[scope][key]
                if value > stat["peak"]:
                    stat.update(peak=value, start=end - self.width)
                limit = self.p[key]
                if value > limit and stat["first_bad_start"] is None:
                    crossing = self.width
                    if self.time >= self.width:
                        crossing = self.time + (limit - old) // slope + 1
                    stat["first_bad_start"] = crossing - self.width
                    self.window_failures[f"{key}.{scope}"] = crossing
                    self.failure[key] = min(self.failure.get(key, crossing), crossing)
        self.time = end

    def advance(self, until: int) -> None:
        """Commit [time, until). The next input may start exactly at until."""
        integer(until, self.time)
        if self.closed:
            raise ValueError("closed stream")
        while self.time < until:
            rates = self._sample()
            self.history.append((self.time + self.width, rates))
            stop = min(until, self.ends[0][0]) if self.ends else until
            while self.time < stop:
                shifted = self.history[0][0] if self.history else stop
                self._integrate(rates, min(shifted, stop))
                if self.history and self.history[0][0] == self.time:
                    _, self.lag = self.history.popleft()
            while self.ends and self.ends[0][0] == self.time:
                _, contact = heapq.heappop(self.ends)
                del self.active[contact]

    def feed(self, chunk: Iterable[Doc]) -> None:
        for item in chunk:
            event_fields(item)
            event = item.copy()
            self.schedule.accept(event)
            self.advance(event["start"])
            c = event["contact"]
            self.active[c] = event
            heapq.heappush(self.ends, (event["end"], c))
            area = (event["end"] - event["start"]) * event["code"]
            self.phases[identity(event)] = area
            pulse = f"{c}.{event['pulse']}"
            self.residual[pulse] = self.residual.get(pulse, 0) + area
            if event["phase"] and self.residual[pulse]:
                self.failure["balance"] = min(self.failure.get("balance", event["end"]), event["end"])

    def finish(self) -> Doc:
        self.schedule.finish()
        self.advance(max([self.width, self.time, *(t for t, _ in self.ends)]))
        self.closed = True
        # Rates are nonnegative. No later window can improve a peak after the last end.
        rules = {key: "FAIL" if key in self.failure else "PASS"
                 for key in (*self.peaks, *WINDOWS, "balance")}
        located = {k: t for k, t in self.failure.items() if k not in WINDOWS}
        located.update(self.window_failures)
        first = min(((t, key) for key, t in located.items()), default=None)
        return {"status": "FAIL" if first else "PASS", "rules": rules, "peaks": self.peaks,
                    "windows": self.windows, "first": list(first) if first else None,
                    "phase_code_ticks": self.phases, "pulse_residual": self.residual,
                    "total_abs": sum(map(abs, self.phases.values())),
                    "max_phase": max(map(abs, self.phases.values()))}


def scan(events: Iterable[Doc], p: Doc) -> Doc:
    stream = Stream(p)
    stream.feed(events)
    return stream.finish()
