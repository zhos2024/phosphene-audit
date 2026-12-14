"""Record the executed GitHub job after all its release checks have passed."""

import hashlib
import json
import os
import platform
from pathlib import Path
from xml.etree import ElementTree


def results(xml, upstream):
    tests = ElementTree.parse(xml).findall(".//testcase")
    passed = [t for t in tests if not any(t.find(k) is not None for k in ("skipped", "failure", "error"))]
    integration = [t for t in passed if t.get("classname", "").endswith(".Integration")]
    if len(tests) < 229 or (upstream and len(integration) < 9):
        raise SystemExit("missing regression or integration results")
    for test in tests:
        optional = (test.get("name") == "test_missing_dependency" if upstream
                    else test.get("classname", "").endswith(".Integration"))
        if test not in passed and not (optional and test.find("skipped") is not None):
            raise SystemExit("unexpected failure or skip")
    if not any(t.get("name") == "test_ten_thousand" for t in passed):
        raise SystemExit("missing differential test")
    return {"collected": len(tests), "passed": len(passed), "integration": len(integration)}


def main():
    folder = Path(os.environ["RUNNER_TEMP"])
    job = os.environ["GITHUB_JOB"]
    files = sorted(Path("dist").glob("*")) if job == "core" else []
    if job == "core" and sorted(p.suffix for p in files) != [".gz", ".whl"]:
        raise SystemExit("expected wheel and sdist")
    evidence = {
        "job": job, "commit": os.environ["GITHUB_SHA"], "run": os.environ["GITHUB_RUN_ID"],
        "attempt": os.environ["GITHUB_RUN_ATTEMPT"], "os": platform.system(),
        "python": platform.python_version(), "tests": results(folder / "tests.xml", job == "upstream"),
        "coverage": json.loads(Path("coverage.json").read_bytes())["totals"],
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (folder / "evidence.json").write_text(json.dumps(evidence, sort_keys=True, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
