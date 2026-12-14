"""Local command line. Never echo file paths or untrusted exception text."""

import argparse
import sys
from pathlib import Path
from typing import NoReturn

from . import __version__, report
from .adapters.lee import fixture
from .adapters.pulse2percept import shared_return
from .schema import Unknown, read
from .witness import outcome

CODES = {"PASS": 0, "FAIL": 1, "UNKNOWN": 2, "UNSUPPORTED": 2, "ERROR": 3}


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError("invalid arguments")


def parser() -> Parser:
    root = Parser(prog="phosphene-audit")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    for name, options in {"validate": "input profile", "audit": "input profile out",
                          "repair": "input profile out", "compare": "before after out",
                          "replay": "witness", "demo": ""}.items():
        command = commands.add_parser(name)
        for option in options.split():
            command.add_argument("--" + option, type=Path, required=True)
        if name == "compare":
            command.add_argument("--mode", choices=("same-source", "independent"),
                                 default="same-source")
        if name == "demo":
            command.add_argument("--case", choices=("lee-tie", "shared-return"), required=True)
            command.add_argument("--out", type=Path)
    return root


def execute(args: argparse.Namespace) -> str:
    if args.command == "replay":
        return report.replay_file(args.witness)
    if args.command == "compare":
        return report.compare(args.before, args.after, args.out, args.mode)
    if args.command == "demo":
        out = args.out or Path("demo-" + args.case)
        if args.case == "lee-tie":
            demo = fixture()
            result = report.tables(demo["input"], demo["profile"], True)
            print("Lee active contacts", result["exact"]["active"], "->", result["after"]["active"])
            return report.write(out, result)
        p = fixture("shared-return")
        runs = {}
        for opposed, label in ((True, "opposed"), (False, "aligned")):
            result = shared_return(opposed)
            data = {"version": 1, "kind": "events", "id": "return", "events": result["events"]}
            runs[label] = report.tables(data, p, False)
            print(label, "total", result["peak_uA"], "return", result["audit"]["peaks"]["max_return"],
                  runs[label]["status"])
        return report.write(out, runs["aligned"], control=runs["opposed"])
    data, p = read(args.input), read(args.profile)
    if args.command == "validate":
        return str(outcome(data, p, False)["status"])
    return report.run(data, p, args.command == "repair", args.out)


def main(argv: list[str] | None = None) -> int:
    try:
        status = execute(parser().parse_args(argv))
    except Unknown as exc:
        print(str(exc), file=sys.stderr)
        status = "UNKNOWN"
    except Exception as exc:  # noqa: BLE001
        print(type(exc).__name__, "check input, integrity and output directory", file=sys.stderr)
        status = "ERROR"
    print(status)
    return CODES[status]
