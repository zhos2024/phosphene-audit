"""Read only the pinned evidence tree. Never execute the smoke driver or notebook cells."""

import argparse
import ast
import base64
import csv
import dataclasses
import hashlib
import io
import json
import random
import sys
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageOps

# The verifier always exercises this checkout, even from a separate host environment.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from phosphene_audit.adapters import lee  # noqa: E402
from phosphene_audit.adapters.pulse2percept import shared_return  # noqa: E402
from phosphene_audit.ledger import scan  # noqa: E402
from phosphene_audit.oracle import reference  # noqa: E402
from phosphene_audit.projection import project  # noqa: E402
from phosphene_audit.schema import require  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "phosphene_audit_smoke"
REPORT = "0549a8cab202e28f1d4aca6367d45192dd68a28a8c56c67a52490e2ac1de4cf4"
LOCK = "c1b194cd48272c03a4a7da8c0dd4f893594420c1f2adfaa28e4f6e0243a5cf4d"
P = lee.fixture()["profile"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    with path.open("rb") as handle:
        require(hashlib.file_digest(handle, "sha256").hexdigest() == expected, path.name)
    return path


def load(path):
    return json.loads(path.read_bytes())


def upstream(root, pins):
    return load_encoder(root / "upstream/lee2026", pins)


def load_encoder(directory, pins):
    """Compile only allowlisted definitions from a digest-verified notebook."""
    nb = next(k for k in pins if k.endswith(".ipynb"))
    book = load(checked(directory / "notebooks" / nb, pins[nb]))
    cfg = load(checked(directory / "summary/Config_Benchmarks.json", pins["Config_Benchmarks.json"]))
    for name in pins:
        if name.endswith(".csv"):
            checked(directory / name, pins[name])
    names = {"Stimulus", "compute_severity", "compute_constraints", "encoder_rate", "encoder_temporal_latency", "project_to_safe", "project_stimulus_to_bounds", "enforce_sparsity", "_base_fp", "resize_to_grid", "ensure_float01", "pil_to_gray_square", "preprocess_coco_image"}
    definitions = []
    for cell in book["cells"]:
        if cell["cell_type"] == "code":
            for node in ast.parse("".join(cell["source"])).body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
                    definitions.append(node)
    require(len(definitions) == len(names) and names == {d.name for d in definitions})
    context = {"np": np, "dataclass": dataclasses.dataclass, "cfg": SimpleNamespace(**cfg["cfg"]),
                   "Image": Image, "ImageOps": ImageOps, "io": io, "__name__": __name__}
    exec(compile(ast.Module(definitions, []), nb, "exec"), context)  # noqa: S102
    return SimpleNamespace(**context)


def encode(lib, x, name):
    function = lib.encoder_rate if name == "rate" else lib.encoder_temporal_latency
    stim = function(lib.ensure_float01(x))
    result = lee.assess(lee.parameters(stim, name), P, True)
    require(result["original"] == lib.compute_severity(stim), "upstream severity")
    fixed = np.asarray(result["output"]["amp"], dtype=stim.amp.dtype).reshape(stim.amp.shape)
    require(project(fixed, P["k"], P["seed"])[0].tobytes() == fixed.tobytes(), "idempotence")
    for key in ("reference", "after"):
        exact = result[key]
        exact["q_float"] = float(Fraction(exact["q"]))
        del exact["excess"]
    return result, stim, fixed


def recalculate(lib, x, name):
    result, stim, fixed = encode(lib, x, name)
    raw = stim.amp
    perturbed = x.copy()
    perturbed[32, 32] = 254 if x[32, 32] == 255 else int(x[32, 32]) + 1
    other, shifted, _ = encode(lib, perturbed, name)
    basic = ("original", "reference", "after")
    audit = {k: result[k] for k in basic}
    first, second = result["reference"], other["reference"]
    jump = abs(first["active"] - second["active"])
    flip = first["violation"] != second["violation"]
    tags = result["classes"]
    stage = ("projection.enforce_sparsity" if result["repair"]["changed"]
             else "compute_constraints.q_total" if tags else None)
    if jump >= 8 or flip:
        tags.append("perturbation")
    alternate, _ = project(raw, P["k"], P["seed"] + 1)
    original_bad = bool(result["original"]["violation"])
    after_bad = result["after"]["violation"]
    audit.update(
        classes=tags, stage=stage, f_hz=stim.f_hz, pw_s=stim.pw_s, dtype=str(raw.dtype),
        amp_sha=sha(raw.tobytes()), fixed_sha=sha(fixed.tobytes()), removed=result["repair"]["removed"],
        alternate_support_diff=int(np.count_nonzero(alternate != fixed)),
        legal=not original_bad and not first["violation"],
        preserved=raw.tobytes() == fixed.tobytes() and original_bad == after_bad,
        decision_repaired=original_bad and not after_bad,
        perturbation=dict(active_jump=jump, exact_flip=flip,
                          support_xor=int(np.count_nonzero((raw > 1e-12) != (shifted.amp > 1e-12))),
                          **{k: other[k] for k in basic}))
    return audit, raw, fixed


def rolling(history):
    q, fixed = [sum(Fraction(r[key]["q"]) for r in history[-4:])
                for key in ("reference", "after")]
    return {"start": max(0, len(history) - 4), "sum_q": str(q), "after_sum_q": str(fixed),
                "limit": "3/50", "exceeded": q > Fraction(3, 50), "after_exceeded": fixed > Fraction(3, 50),
                "phase_audit": "UNSUPPORTED"}


def check_split(root, lock, lib, archive, split, seen, witnesses):
    logs = iter(map(json.loads, (root / f"{split}_frames.jsonl").read_bytes().splitlines()))
    totals = Counter()
    tied = set()
    residuals = []
    for video in lock["plan"][split]:
        histories = {"rate": [], "temporal": []}
        tags_seen = set()
        with np.load(root / f"{split}_{video}.npz", allow_pickle=False) as arrays:
            for t in range(16):
                member = f"DAVIS/JPEGImages/480p/{video}/{t:05d}.jpg"
                jpeg = archive.read(member)
                require(sha(jpeg) not in seen, "repeated image")
                seen.add(sha(jpeg))
                with Image.open(io.BytesIO(jpeg)) as image:
                    x = lib.preprocess_coco_image({"image": image})
                require(np.array_equal(x, arrays[f"x{t}"]), "image preprocessing")
                for name in ("temporal", "rate"):
                    r, raw, fixed = recalculate(lib, x, name)
                    key = f"{name}_{t}"
                    require(arrays[key].tobytes() == raw.tobytes() and
                            arrays[key + "_fixed"].tobytes() == fixed.tobytes(), "parameter bytes")
                    history = histories[name]
                    history.append(r)
                    meta = {"video": video, "frame": t, "encoder": name,
                                "input_sha": sha(x.tobytes()), "jpeg_sha": sha(jpeg)}
                    require(next(logs) == dict(**meta, audit=r, rolling=rolling(history)),
                            f"record mismatch {split}/{video}/{t}/{name}")
                    totals["records"] += 1
                    tags = set(r["classes"])
                    if "K_tie" in tags:
                        require(r["removed"] > 0 and r["decision_repaired"], "unfixed tie")
                        tied.add((video, t))
                        totals["trimmed"] += 1
                        tags.add("eligibility_change")
                    else:
                        require(r["amp_sha"] == r["fixed_sha"], "off-target edit")
                    if r["legal"]:
                        require(r["preserved"], "changed legal record")
                        totals["legal"] += 1
                    if "float_fp" in tags:
                        require(r["decision_repaired"] and not r["removed"])
                        totals["corrected"] += 1
                    if r["after"]["violation"]:
                        excess = Fraction(r["after"]["q"]) - Fraction(P["q_max"])
                        require(excess > 0)
                        residuals.append({"video": video, "frame": t, "encoder": name,
                                              "excess": str(excess), "missed": "false_negative" in tags})
                        totals["missed" if "false_negative" in tags else "both_failed"] += 1
                    for tag in tags:
                        if (name, tag) in tags_seen:
                            continue
                        tags_seen.add((name, tag))
                        filename = f"{split}_{video}_{name}_{tag}.json"
                        w = load(root / "witnesses" / filename)
                        expect = dict(**meta, record=r, member=member, kind="lee", category=tag,
                                      split=split, initial_state="stateless", manifest=lock["sha256"])
                        require(all(w[k] == v for k, v in expect.items()) and
                                base64.b64decode(w["uint8_64x64"], validate=True) == x.tobytes(),
                                filename)
                        witnesses.add(filename)
        for history in histories.values():
            targets = {i for i, r in enumerate(history) if {"K_tie", "float_fp"} & set(r["classes"])}
            for i, r in enumerate(history):
                if r["legal"] and targets.intersection({i - 1, i + 1}):
                    require(r["preserved"])
                    totals["adjacent"] += 1
    require(next(logs, None) is None)
    stats = (totals["records"], totals["legal"], totals["adjacent"], totals["corrected"],
             totals["trimmed"], totals["both_failed"], totals["missed"], len(tied),
             len({v for v, _ in tied}), len(residuals))
    require(stats == {"dev": (128, 67, 25, 20, 18, 21, 2, 9, 4, 23),
                      "smoke": (512, 284, 108, 99, 20, 94, 15, 10, 7, 109)}[split], str(stats))
    return {"counts": dict(totals), "tie_frames": sorted(tied), "residuals": residuals}


def check_appendices(root, report, lib):
    baseline = report["gate1"]["appendices"]
    with np.load(root / "appendix_A.npz", allow_pickle=False) as arrays:
        for case in baseline["A"]:
            bit = case["bit"]
            x = arrays[f"x{bit}"]
            name = "rate" if case["encoder"] == "encoder_rate" else "temporal"
            actual, stim, _ = encode(lib, x, name)
            require(stim.amp.tobytes() == arrays[case["encoder"] + str(bit)].tobytes())
            require(actual["original"] == case["original"] and actual["reference"] == case["exact"])
        amp = np.zeros((16, 16), dtype=np.float32)
        amp.flat[:41] = 1
        tie = lib.project_to_safe(lib.Stimulus(amp, lib.cfg.f_min, lib.cfg.pw_min))
        require(np.array_equal(tie.amp, arrays["tie"]))
        require(lib.compute_severity(tie) == baseline["tie"])
    for dataset, expected in baseline["B"].items():
        table = root / "upstream/lee2026" / dataset / "tables/TableStress_PerfSafety_ByEncoderOpLevel.csv"
        with table.open(encoding="utf-8-sig", newline="") as stream:
            values = [float(row["max_severity"]) for row in csv.DictReader(stream)
                      if row["op"] != "clean" and float(row["level"]) > 0]
        large = [v for v in values if v > 1e-6]
        counts = [len(values), sum(0 < v <= 1e-6 for v in values), len(large),
                  sum(abs(round(v * 40) - v * 40) < 1e-9 for v in large),
                  sum(abs(v - 5.4) < 1e-9 for v in values)]
        require(counts == expected["counts"], dataset)


def check_event_log(root):
    p = lee.fixture("shared-return")
    with (root / "core_1.jsonl").open("rb") as handle:
        header = json.loads(next(handle))
        require(all(header["profile"][k] == v for k, v in p.items()
                    if k not in ("deadline_frames", "kind")))
        count = 0
        for line in handle:
            row = json.loads(line)
            require(row["id"] == count)
            events, expected = row["events"], row["decision"]
            fresh = scan(events, p)
            require(fresh == reference(events, p), f"independent event {count}")
            # Frozen files also annotate the contributing phase IDs.
            for scope, metrics in expected["windows"].items():
                for metric in metrics.values():
                    start = metric["start"]
                    ids = [f"{e['contact']}.{e['pulse']}.{e['phase']}" for e in events
                           if e["end"] > start and e["start"] < start + p["window"]
                           and scope in ("all", str(e["contact"]), e["group"])]
                    require(metric.pop("events") == ids)
            if expected["first"]:
                expected["first"] = expected["first"][:2]
            require(fresh == expected, f"historical event {count}")
            count += 1
    require(count == 1001)
    return count


def p2p_witness(root, lock):
    w = load(root / "witnesses/p2p.json")
    require(w["manifest"] == lock["sha256"] and w["increment"])
    for opposed, old in zip((False, True), w["paired_records"], strict=True):
        fresh = shared_return(opposed)
        require(fresh["ir"] == old["ir"] and fresh["events"] == old["events"])
        require(fresh["balanced"] and fresh["peak_uA"] == old["peak"] == 200)
        current = fresh["audit"]
        require(reference(fresh["events"], lee.fixture("shared-return")) == current)
        expected = old["audit"]
        if expected["first"]:
            expected["first"] = expected["first"][:2]
        for scope in expected["windows"].values():
            for item in scope.values():
                del item["events"]
        require(expected == current, "pulse2percept audit")


def verify(root):
    report = load(checked(root / "smoke_report.json", REPORT))
    lock = load(checked(root / "smoke_manifest_lock.json", LOCK))
    body = {k: v for k, v in lock.items() if k != "sha256"}
    require(sha(json.dumps(body, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False).encode()) == lock["sha256"] == report["manifest_sha256"])
    plan = lock["plan"]
    for folder, entries in [(root, report["artifacts_sha256"]),
                            (root / ".venv/Lib/site-packages/pulse2percept", plan["p2p_sources"])]:
        for path, expected in entries.items():
            checked(folder / path, expected)
    require(len(report["artifacts_sha256"]) == 169 and len(plan["p2p_sources"]) == 209)
    pins = plan["hashes"]
    for filename in ("env_and_upstream_inventory.json", "run_phosphene_smoke.py"):
        checked(root / filename, pins[filename])
    lib = upstream(root, pins)
    archive = "DAVIS-2017-trainval-480p.zip"
    witnesses = set()
    seen = set()
    with zipfile.ZipFile(checked(root / "data" / archive, pins[archive])) as z:
        videos = sorted(z.read("DAVIS/ImageSets/2017/train.txt").decode().split())
        random.Random(plan["seed"]).shuffle(videos)
        require(videos == plan["train_sorted_then_python_shuffle"])
        require(plan["dev"] + plan["smoke"] == videos[:20])
        result = {s: check_split(root, lock, lib, z, s, seen, witnesses) for s in ("dev", "smoke")}
    check_appendices(root, report, lib)
    event_count = check_event_log(root)
    p2p_witness(root, lock)
    witnesses.add("p2p.json")
    require(len(seen) == 320 and len(witnesses) == 137)
    require(witnesses == {p.name for p in (root / "witnesses").glob("*.json")})
    return dict(status="PASS", witnesses=len(witnesses), events=event_count, **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    print(json.dumps(verify(parser.parse_args().root), sort_keys=True))
