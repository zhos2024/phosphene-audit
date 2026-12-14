import json
from pathlib import Path

totals = json.loads(Path("coverage.json").read_bytes())["totals"]
for key, minimum in (("statements", 95), ("branches", 95)):
    observed = 100 * totals["covered_" + ("lines" if key == "statements" else key)] / totals["num_" + key]
    print(f"{key} {observed:.2f}%")
    if observed < minimum:
        raise SystemExit(f"{key} below {minimum}%")
