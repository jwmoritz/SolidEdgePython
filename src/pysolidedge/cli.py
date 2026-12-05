"""Command-line interface: ``pysolidedge`` or ``python -m pysolidedge``.

Commands:
    info                      Show the library version and any running Solid Edge.
    export FILES... -f stp    Convert models to another format in a hidden Solid Edge.
    props FILE                Print a document's file properties as JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .application import SolidEdge
from .exceptions import NotConnectedError, SolidEdgeError

MODEL_PATTERNS = ("*.par", "*.psm", "*.asm", "*.dft")


def _expand(paths: Sequence[Path]) -> list[Path]:
    """Files as given, plus every Solid Edge document inside given folders."""
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(p for pattern in MODEL_PATTERNS for p in path.glob(pattern)))
        else:
            files.append(path)
    return files


def cmd_info(args: argparse.Namespace) -> int:
    print(f"pysolidedge {__version__}")
    try:
        se = SolidEdge.attach()
    except NotConnectedError:
        print("Solid Edge: not running")
        return 0
    print(f"Solid Edge: {se.version} (running)")
    for doc in se.documents:
        print(f"  {doc.type.name.lower():<12} {doc.full_name or doc.name}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    files = _expand(args.paths)
    if not files:
        print("No Solid Edge documents found.", file=sys.stderr)
        return 1
    fmt = args.format.lstrip(".")
    failures = 0
    # A separate hidden instance, so an interactive Solid Edge session is left alone.
    with SolidEdge.launch(visible=False) as se, se.batch():
        for file in files:
            target_dir = args.out or file.parent
            target = target_dir / f"{file.stem}.{fmt}"
            try:
                with se.open(file) as doc:
                    doc.export(target)
                print(f"{file} -> {target}")
            except SolidEdgeError as exc:
                failures += 1
                print(f"FAILED {file}: {exc}", file=sys.stderr)
    return 1 if failures else 0


def cmd_props(args: argparse.Namespace) -> int:
    with SolidEdge.launch(visible=False) as se, se.open(args.file) as doc:
        data = doc.properties.to_dict()
    print(json.dumps(data, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pysolidedge", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="show the library version and any running Solid Edge")
    info.set_defaults(func=cmd_info)

    export = sub.add_parser("export", help="convert documents (stp, igs, x_t, stl, pdf, ...)")
    export.add_argument("paths", nargs="+", type=Path, help="files or folders")
    export.add_argument("-f", "--format", default="stp", help="target extension (default: stp)")
    export.add_argument("-o", "--out", type=Path, help="output folder (default: next to each file)")
    export.set_defaults(func=cmd_export)

    props = sub.add_parser("props", help="print a document's file properties as JSON")
    props.add_argument("file", type=Path)
    props.set_defaults(func=cmd_props)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SolidEdgeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
