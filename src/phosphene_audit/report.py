"""Machine-readable run bundles and separate human-readable decision tables."""

import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from . import __version__
from .schema import Doc, Unknown, canonical, digest, read, record, require
from .witness import create, outcome, replay


def tables(data: Doc, p: Doc, repair: bool) -> Doc:
    clean = record(data, p)
    result = outcome(clean, p, repair)
    if p["kind"] == "lee":
        after = result["after"]
        return {"input": clean, "profile": p, "repair_requested": repair, "status": result["status"],
                    "original": result["original"], "exact": result["reference"],
                    "classes": result["classes"], "phase_audit": "UNSUPPORTED",
                    "repair": result["repair"] or {"status": "NOT_APPLICABLE"},
                    "output": result["output"], "after": after,
                    "residual": after["excess"] if after["violation"] else {}}
    return {"input": clean, "profile": p, "repair_requested": repair, "status": result["status"],
                "original": {"status": "NOT_APPLICABLE"}, "exact": result,
                "repair": {"status": "NOT_APPLICABLE"}, "output": clean, "after": result,
                "residual": event_excess(result, p)}


def event_excess(result: Doc, p: Doc) -> Doc:
    residual: Doc = {}
    for key, status in result["rules"].items():
        if status == "PASS":
            continue
        if "peaks" not in result:
            residual[key] = {"position": result["first"][0]}
        elif key == "balance":
            residual[key] = max(map(abs, result["pulse_residual"].values()))
        elif key in result["peaks"]:
            residual[key] = result["peaks"][key] - p[key]
        else:
            residual[key] = max(w[key]["peak"] for w in result["windows"].values()) - p[key]
    return residual


def markdown(audit: Doc) -> bytes:
    lines = ["# Offline audit", "", "**" + audit["status"] + "**", "",
             "Declared limits only. Return topology is assumed. Square integrals are proxies.", ""]
    if audit["status"] == "UNKNOWN":
        return ("\n".join(lines) + str(audit["reason"]) + "\n").encode()
    for name in ("original", "exact", "repair", "after", "residual", "comparison"):
        if name in audit:
            lines += ["## " + name.title(), "", "| Field | Value |", "| --- | --- |"]
            for k, v in audit[name].items():
                lines.append(f"| {k} | `{canonical(v).decode()}` |")
            if not audit[name]:
                lines.append("| Failures | 0 |")
            lines.append("")
    return "\n".join(lines).encode()


def _bundle(audit: Doc) -> dict[str, bytes]:
    files = {"audit.json": canonical(audit) + b"\n", "report.md": markdown(audit)}
    correction = "float_fp" in audit.get("classes", [])
    if audit["status"] == "FAIL" or audit["exact"].get("violation") or correction:
        # Include the original failure when repair succeeded.
        w = create(audit["input"], audit["profile"],
                   audit["repair_requested"] and audit["status"] == "FAIL",
                   "original" if correction else "exact")
        replay(w)
        files["witness.json"] = canonical(w) + b"\n"
    manifest = {"version": __version__, "status": audit["status"],
                "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    files["manifest.json"] = canonical(manifest) + b"\n"
    return files


MEMBERS = ("audit.json", "report.md", "witness.json", "manifest.json")


def write(out: Path, audit: Doc, *, control: Doc | None = None) -> str:
    files = _bundle(audit)
    if control is not None:
        files = {**{"opposed/" + k: v for k, v in _bundle(control).items()}, **files}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent, prefix=".audit-") as tmp:
        stage = Path(tmp) / "run"
        for name, content in files.items():
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).write_bytes(content)
        if not out.exists():
            stage.rename(out)
        else:
            # Callers may supply a directory containing their input files.
            # Exclusive links prevent replacement even if another writer races us.
            require(not any(os.path.lexists(out / k) for k in MEMBERS), "existing run")
            published: list[Path] = []
            if control is not None:
                (out / "opposed").mkdir()
            try:
                for name in files:  # Publish the outer manifest last.
                    (out / name).hardlink_to(stage / name)
                    published.append(out / name)
            except OSError:
                for path in published:
                    path.unlink()
                if control is not None:
                    (out / "opposed").rmdir()
                raise
    return str(audit["status"])


def run(data: Doc, p: Doc, repair: bool, out: Path) -> str:
    try:
        audit = tables(data, p, repair)
    except Unknown as exc:
        audit = {"status": "UNKNOWN", "reason": str(exc), "original": {}, "exact": {},
                 "repair": {}, "residual": {}}
    return write(out, audit)


def _comparison(a: Doc, b: Doc, mode: str) -> Doc:
    require(mode in ("same-source", "independent"))
    require(canonical(a["profile"]) == canonical(b["profile"]), "comparison profile mismatch")
    left, right = digest(a["input"]), digest(b["input"])
    require(mode == "independent" or left == right, "comparison source mismatch")
    summary = {"mode": mode, "before_source_sha256": left, "after_source_sha256": right,
               "before": a["status"], "after": b["status"], "before_sha256": digest(a),
               "after_sha256": digest(b), "output_changed": canonical(a["output"]) != canonical(b["output"]),
               "before_residual": a["residual"], "after_residual": b["residual"]}
    return {**b, "comparison": summary, "baseline": a["input"],
            "baseline_repair": a["repair_requested"]}


def _verify(directory: Path) -> tuple[Doc, bytes | None]:
    manifest = read(directory / "manifest.json")
    require(manifest["version"] == __version__)
    hashes = manifest["sha256"]
    require({"audit.json", "report.md"} <= set(hashes) <= set(MEMBERS[:-1]))
    require(("witness.json" in hashes) == os.path.lexists(directory / "witness.json"))
    files = {name: (directory / name).read_bytes() for name in hashes}
    for name, content in files.items():
        require(hashlib.sha256(content).hexdigest() == hashes[name], "bundle digest mismatch")
    audit = read(directory / "audit.json")
    require(audit["status"] == manifest["status"])
    if audit["status"] == "UNKNOWN":
        require("witness.json" not in hashes)
        raise Unknown("incomplete comparison")
    require(type(audit["repair_requested"]) is bool)
    expected = tables(audit["input"], audit["profile"], audit["repair_requested"])
    if "comparison" in audit:
        require(type(audit["baseline_repair"]) is bool)
        baseline = tables(audit["baseline"], audit["profile"], audit["baseline_repair"])
        expected = _comparison(baseline, expected, audit["comparison"]["mode"])
    # Recreate the deterministic reduction and criteria from the full input.
    # Bind all bytes, including the witness, to the recomputed run.
    generated = _bundle(expected)
    require(canonical(manifest) == generated.pop("manifest.json").rstrip(),
            "manifest disagrees with regenerated run")
    require(files == generated, "run disagrees with source")
    return expected, files.get("witness.json")


def load_run(path: Path) -> Doc:
    require(path.is_dir() or path.name == "audit.json", "expected run or audit.json")
    return _verify(path if path.is_dir() else path.parent)[0]


def replay_file(path: Path) -> str:
    if any(os.path.lexists(path.parent / name) for name in MEMBERS if name != "witness.json"):
        _, verified = _verify(path.parent)
        require(verified is not None and path.read_bytes() == verified, "unbound witness")
        print("Verified run and witness")
        return "FAIL"
    result = replay(read(path))
    print("Standalone replay only, original run unavailable")
    return str(result["status"])


def compare(before: Path, after: Path, out: Path, mode: str = "same-source") -> str:
    a, b = load_run(before), load_run(after)
    require("comparison" not in a and "comparison" not in b, "expected audit or repair runs")
    return write(out, _comparison(a, b, mode))
