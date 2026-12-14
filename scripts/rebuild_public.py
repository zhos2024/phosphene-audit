"""Recompute both Lee splits from licensed inputs without a historical run tree."""

import argparse
import hashlib
import io
import json
import random
import zipfile
from collections import Counter
from pathlib import Path

from PIL import Image
from verify_frozen_evidence import checked, load, load_encoder, recalculate, rolling, sha

from phosphene_audit.adapters.pulse2percept import shared_return
from phosphene_audit.schema import canonical, require


def rebuild_split(lib, archive, videos, seen):
    stream = hashlib.sha256()
    totals = Counter()
    for video in videos:
        histories = {"temporal": [], "rate": []}
        for t in range(16):
            jpeg = archive.read(f"DAVIS/JPEGImages/480p/{video}/{t:05d}.jpg")
            jpeg_sha = sha(jpeg)
            require(jpeg_sha not in seen, "repeated image")
            seen.add(jpeg_sha)
            with Image.open(io.BytesIO(jpeg)) as image:
                x = lib.preprocess_coco_image({"image": image})
            for name, history in histories.items():
                r, _, _ = recalculate(lib, x, name)
                history.append(r)
                row = {"video": video, "frame": t, "encoder": name,
                       "input_sha": sha(x.tobytes()), "jpeg_sha": jpeg_sha,
                       "audit": r, "rolling": rolling(history)}
                stream.update(canonical(row) + b"\n")
                totals["records"] += 1
                totals["legal"] += r["legal"]
                totals["corrected"] += "float_fp" in r["classes"]
                totals["trimmed"] += bool(r["removed"])
                if r["after"]["violation"]:
                    totals["residual"] += 1
                    totals["missed" if "false_negative" in r["classes"] else "both_failed"] += 1
        for history in histories.values():
            targets = {i for i, r in enumerate(history) if {"K_tie", "float_fp"} & set(r["classes"])}
            totals["adjacent"] += sum(r["legal"] and bool({i-1, i+1} & targets)
                                      for i, r in enumerate(history))
    return {**totals, "jsonl_sha256": stream.hexdigest()}


def rebuild(lee_dir, davis):
    expected = load(Path(__file__).with_name("public_results.json"))
    pins = expected["inputs"]
    lib = load_encoder(lee_dir, pins)
    seen = set()
    result = {}
    with zipfile.ZipFile(checked(davis, pins["DAVIS-2017-trainval-480p.zip"])) as archive:
        videos = sorted(archive.read("DAVIS/ImageSets/2017/train.txt").decode().split())
        random.Random(expected["seed"]).shuffle(videos)
        for split, names in (("dev", videos[:4]), ("smoke", videos[4:20])):
            result[split] = rebuild_split(lib, archive, names, seen)
            require(result[split] == expected[split], f"{split} mismatch {result[split]}")
    require(len(seen) == 320)
    for opposed, limit, status in ((False, 200, "FAIL"), (True, 0, "PASS")):
        pair = shared_return(opposed)
        require(pair["balanced"] and pair["peak_uA"] == 200)
        require(pair["audit"]["peaks"]["max_return"] == limit and pair["audit"]["status"] == status)
    return {"mode": "public-rebuild", "status": "PASS", "images": len(seen),
            "paired_control": "PASS", **result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lee-dir", required=True, type=Path)
    parser.add_argument("--davis", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(rebuild(args.lee_dir, args.davis), sort_keys=True))
