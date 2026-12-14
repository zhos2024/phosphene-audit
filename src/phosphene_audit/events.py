"""Online schedule checks for the production scanner."""

from fractions import Fraction

from .schema import Doc, Unknown, require


class Violation(Exception):
    def __init__(self, rule: str, position: int):
        self.rule = rule
        self.position = position
        super().__init__(rule)


def ticks(milliseconds: int | Fraction, tick_ms: int | Fraction) -> int:
    require(all(type(x) in (int, Fraction) for x in (milliseconds, tick_ms)))
    require(tick_ms > 0 and milliseconds >= 0)
    delta = Fraction(milliseconds) / tick_ms
    if delta.denominator != 1:
        raise Unknown("off-grid timing")
    return int(delta)


def identity(event: Doc) -> str:
    return f"{event['contact']}.{event['pulse']}.{event['phase']}"


class Schedule:
    """Open pairs and contact availability persist across arbitrary chunk boundaries."""

    def __init__(self, p: Doc):
        self.profile = p
        self.pending: dict[int, Doc] = {}
        self.end: dict[int, int] = {}
        self.seen: set[str] = set()
        self.previous = (-1, -1, -1, -1)

    def accept(self, event: Doc) -> None:
        p = self.profile
        index = len(self.seen)
        c, pulse, phase = event["contact"], event["pulse"], event["phase"]
        a, b = event["start"], event["end"]
        key = (a, c, pulse, phase)
        if p["groups"].get(str(c)) != event["group"]:
            raise Violation("topology", index)
        if not (0 <= pulse < 2**31 and phase in (0, 1) and 0 <= a < b <= p["max_tick"]):
            raise Violation("range", index)
        if not 0 < abs(event["code"]) <= p["code_limit"]:
            raise Violation("code", index)
        if identity(event) in self.seen:
            raise Violation("duplicate", index)
        if key < self.previous:
            raise Violation("order", index)
        if self.end.get(c, 0) > a:
            raise Violation("overlap", index)
        if phase == 0:
            if c in self.pending:
                raise Unknown("missing closing phase")
            self.pending[c] = event
        opening = self.pending.get(c)
        if opening is None or opening["pulse"] != pulse:
            raise Unknown("missing opening phase")
        frame = opening["start"] // p["frame_ticks"]
        cutoff = (frame + p["deadline_frames"]) * p["frame_ticks"]
        if event["frame"] != frame or event["deadline"] != cutoff or b > cutoff:
            raise Violation("deadline", index)
        if phase:
            if opening["code"] * event["code"] >= 0:
                raise Violation("polarity", index)
            del self.pending[c]
        self.previous = key
        self.seen.add(identity(event))
        self.end[c] = b

    def finish(self) -> None:
        if not self.seen or self.pending:
            raise Unknown("empty schedule or incomplete pair")
