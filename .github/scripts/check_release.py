"""Inspect sources and archive contents. No dependence on Git or external tools."""

import re
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

FORBIDDEN = {".nwb", ".mat", ".npz", ".npy", ".pt", ".pth", ".jpg", ".jpeg",
             ".png", ".zip", ".log", ".pyc", ".pyo", ".ipynb", ".onnx", ".safetensors"}
PRIVATE = re.compile(rb"(?i)" + b"ze" + rb"us|[a-z]:[\\/]+users|/u" + rb"sers/|/ho" + rb"me/[^/]+/")
IGNORE = {".git", "build", "dist", ".venv", ".ruff_cache", ".mypy_cache", ".pytest_cache",
          "__pycache__", "htmlcov"}
MODULES = {"__init__", "__main__", "schema", "numeric", "projection", "events", "ledger",
           "oracle", "report", "cli", "witness", "adapters/__init__", "adapters/lee",
           "adapters/pulse2percept"}
PAYLOAD = {"phosphene_audit/" + name + ".py" for name in MODULES} | {
    "phosphene_audit/fixtures/lee-tie.json", "phosphene_audit/fixtures/shared-return.json"}


def check(name, content):
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or path.suffix.lower() in FORBIDDEN
            or {"data", "__pycache__", ".venv", "upstream"} & set(path.parts)):
        raise ValueError("forbidden release member " + path.name)
    if PRIVATE.search(content) or PRIVATE.search(name.encode()):
        raise ValueError("private identifier in " + path.name)


def archive(path):
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as wheel:
            actual = set()
            for name in wheel.namelist():
                check(name, wheel.read(name))
                if not name.startswith("phosphene_audit-1.0.0.dist-info/"):
                    actual.add(name)
            if actual != PAYLOAD:
                raise ValueError(f"unexpected wheel contents {actual ^ PAYLOAD}")
    else:
        with tarfile.open(path, "r:gz") as source:
            for member in source:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError("unexpected archive link")
                check(member.name, source.extractfile(member).read())


def main():
    root = Path(__file__).resolve().parents[2]
    for item in root.rglob("*"):
        relative = item.relative_to(root)
        if IGNORE.intersection(relative.parts) or item.name.startswith(".coverage"):
            continue
        if item.is_file():
            check(relative.as_posix(), item.read_bytes())
    for name in sys.argv[1:]:
        archive(Path(name))
    print("Release contents checked")


if __name__ == "__main__":
    main()
