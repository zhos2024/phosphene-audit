"""Deterministic counterexamples with explicit zero prehistory."""

from .adapters.lee import assess
from .events import Violation
from .ledger import scan
from .schema import Doc, Unknown, canonical, digest, fields, record, require


def outcome(data: Doc, p: Doc, repair: bool) -> Doc:
    clean = record(data, p)
    if clean["kind"] == "lee":
        result = assess(clean, p, repair)
        result["status"] = "FAIL" if result["after"]["violation"] else "PASS"
        result["first"] = next((k for k, ok in result["after"]["rules"].items() if not ok), None)
        return result
    try:
        return scan(clean["events"], p)
    except Violation as exc:
        return {"status": "FAIL", "first": [exc.position, exc.rule], "rules": {exc.rule: "FAIL"}}


def reduce_events(data: Doc, p: Doc, first: list[int | str]) -> Doc:
    """Drop channels then complete pulses, preserving the first rule and its location.

    Absolute times are kept. Every candidate starts from zero at tick 0 and is
    reevaluated including whatever warm-up is necessary to reproduce the failure.
    """
    rows = data["events"]
    for names in (("contact",), ("contact", "pulse")):
        def key(row: Doc, fields: tuple[str, ...] = names) -> tuple[int, ...]:
            return tuple(row[k] for k in fields)

        for value in reversed(list(dict.fromkeys(map(key, rows)))):
            candidate = [e for e in rows if key(e) != value]
            if not candidate:
                continue
            try:
                result = outcome({**data, "events": candidate}, p, False)
            except Unknown:
                continue
            if result["first"] == first:
                rows = candidate
    return {**data, "events": rows}


def _observe(data: Doc, p: Doc, repair: bool, criterion: str) -> Doc:
    result = outcome(data, p, repair)
    if criterion == "original":
        require(p["kind"] == "lee" and not repair and "float_fp" in result["classes"])
        result.update(status="FAIL", first="original", exact_status="PASS")
    else:
        require(criterion == "exact")
    return result


def create(data: Doc, p: Doc, repair: bool = False, criterion: str = "exact") -> Doc:
    clean = record(data, p)
    observed = _observe(clean, p, repair, criterion)
    require(observed["status"] == "FAIL", "no failure to witness")
    reduced = reduce_events(clean, p, observed["first"]) if p["kind"] == "events" else clean
    expected = _observe(reduced, p, repair, criterion)
    body = {"version": 1, "input": reduced, "profile": p, "repair": repair, "initial": "zero-at-tick-0",
                "criterion": criterion, "source_sha256": digest(clean), "expected": expected}
    return {"body": body, "sha256": digest(body)}


def replay(witness: Doc) -> Doc:
    try:
        return _replay(witness)
    except Unknown as exc:
        raise ValueError("incomplete witness") from exc


def _replay(witness: Doc) -> Doc:
    fields(witness, "body sha256")
    body = witness["body"]
    require(digest(body) == witness["sha256"], "witness digest mismatch")
    fields(body, "version input profile repair initial source_sha256 expected criterion")
    require(body["initial"] == "zero-at-tick-0" and type(body["version"]) is int
            and body["version"] == 1
            and type(body["repair"]) is bool)
    source = body["source_sha256"]
    require(isinstance(source, str) and len(source) == 64
            and all(c in "0123456789abcdef" for c in source))
    clean = record(body["input"], body["profile"])
    require(canonical(clean) == canonical(body["input"]))
    if clean["kind"] == "lee":
        require(digest(clean) == source, "witness source digest mismatch")
    actual = _observe(body["input"], body["profile"], body["repair"], body["criterion"])
    require(actual["status"] == "FAIL" and canonical(actual) == canonical(body["expected"]),
            "replay disagreement")
    return actual
