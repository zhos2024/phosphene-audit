"""Build isolation checks that never import from the checkout."""

import os
import subprocess
import tempfile
import venv
from pathlib import Path

wheel, = Path("dist").resolve().glob("*.whl")
with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    env = directory / "env"
    venv.create(env, with_pip=True)
    bins = env / ("Scripts" if os.name == "nt" else "bin")
    python = bins / ("python.exe" if os.name == "nt" else "python")
    command = bins / ("phosphene-audit.exe" if os.name == "nt" else "phosphene-audit")
    os.environ.pop("PYTHONPATH", None)
    subprocess.run([python, "-m", "pip", "install", wheel, "numpy==2.3.5"], cwd=tmp, check=True)
    for index, program in enumerate(([command], [python, "-I", "-m", "phosphene_audit"])):
        if subprocess.check_output([*program, "--version"], cwd=tmp).strip() != b"1.0.0":
            raise SystemExit("wrong version")
        subprocess.run([*program, "demo", "--case", "lee-tie", "--out", f"demo-{index}"],
                       cwd=tmp, check=True)
    if subprocess.run([command, "demo", "--case", "shared-return"], check=False, cwd=tmp).returncode != 2:
        raise SystemExit("optional dependency handling failed")
    if subprocess.run([command, "replay", "--witness", "demo-0/witness.json"],
                      check=False, cwd=tmp).returncode != 1:
        raise SystemExit("witness replay failed")
