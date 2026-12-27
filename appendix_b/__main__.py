"""Command line entry point for the dependency-free SDK."""
import argparse
import json
from pathlib import Path
import sys

from . import __version__, loads, make_check, replay, verify


def main(argv=None):
    parser = argparse.ArgumentParser(prog="appendix-b", description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("example", help="Print an editable example check.")
    for command, help_text in [("verify", "Run a check."), ("replay", "Recompute and compare a report.")]:
        p = commands.add_parser(command, help=help_text)
        p.add_argument("file", help="JSON file or - for stdin")
        p.add_argument("-o", "--output", type=Path, help="Write JSON to a file instead of stdout")
    args = parser.parse_args(argv)
    try:
        status = 0
        if args.action == "example":
            out = make_check("prime(n*n + n + 41)", 0, 100, negative_control="prime(n*n + n + 40)",
                             expected="refuted", assumptions="Check primality at every integer in the interval.")
        else:
            if args.file == "-":
                doc = loads(sys.stdin.buffer.read(65537).decode("utf-8-sig"))
            else:
                path = Path(args.file)
                if args.output and path.resolve() == args.output.resolve():
                    raise ValueError("Use a separate output file to preserve the input.")
                with path.open("rb") as stream:
                    doc = loads(stream.read(65537).decode("utf-8-sig"))
            if args.action == "verify":
                out = result = verify(doc)
                ok = result["matches_expected"]
            else:
                out = replay(doc)
                result = out["report"]
                ok = out["reproduced"] and result["matches_expected"]
            status = 2 if result["verdict"] == "inconclusive" else 0 if ok else 1
        text = json.dumps(out, indent=2, sort_keys=True) + "\n"
        if getattr(args, "output", None):
            args.output.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return status
    except (OSError, ValueError, RecursionError) as exc:
        print(f"appendix-b: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
