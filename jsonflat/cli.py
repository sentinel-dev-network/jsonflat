"""Command-line entry point for jsonflat.

Usage:
    jsonflat [FILE]                   flatten JSON to path=value lines
    jsonflat -u [FILE]                unflatten path=value lines back to JSON
    jsonflat --format json [FILE]     flatten and emit {path: value} JSON dict
    jsonflat -u --format json [FILE]  read {path: value} JSON dict and unflatten

Reads stdin when FILE is absent or "-".
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Iterable

from . import __version__
from .core import Config, ParseError, flatten, unflatten


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="jsonflat",
        description="Flatten JSON to grep-able dot-paths and back.",
    )
    p.add_argument("file", nargs="?", default="-",
                   help="input file, or '-' / omitted for stdin")
    p.add_argument("-u", "--unflatten", action="store_true",
                   help="invert: read flat paths, write nested JSON")
    p.add_argument("--sep", default=".",
                   help="path separator between dict-key segments (default '.')")
    p.add_argument("--array-notation", choices=("bracket", "dot"), default="bracket",
                   help="how list indices appear in paths (default 'bracket')")
    p.add_argument("--format", choices=("lines", "json"), default="lines",
                   help="input/output format for the flat side (default 'lines')")
    p.add_argument("--indent", type=int, default=2,
                   help="JSON output indent (default 2; use 0 for compact)")
    p.add_argument("-V", "--version", action="version",
                   version=f"jsonflat {__version__}")
    return p


def _read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _emit_lines(flat: dict[str, Any], out) -> None:
    # Deterministic ordering (insertion order = walk order from flatten).
    for path, value in flat.items():
        out.write(f"{path}={json.dumps(value, ensure_ascii=False)}\n")


def _parse_lines(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r")
        if not line or line.lstrip().startswith("#"):
            continue
        eq = line.find("=")
        if eq < 0:
            raise ParseError(f"line {lineno}: missing '=' in {raw!r}")
        path = line[:eq]
        value_text = line[eq + 1:]
        try:
            value = json.loads(value_text)
        except json.JSONDecodeError as e:
            raise ParseError(f"line {lineno}: value is not valid JSON ({e.msg})")
        if path in result:
            raise ParseError(f"line {lineno}: duplicate path {path!r}")
        result[path] = value
    return result


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    cfg = Config(sep=args.sep, array_notation=args.array_notation)
    try:
        text = _read_text(args.file)
        if args.unflatten:
            if args.format == "json":
                flat = json.loads(text)
                if not isinstance(flat, dict):
                    raise ParseError("input JSON must be an object of {path: value}")
            else:
                flat = _parse_lines(text)
            result = unflatten(flat, cfg)
            indent = args.indent if args.indent > 0 else None
            json.dump(result, sys.stdout, ensure_ascii=False, indent=indent)
            sys.stdout.write("\n")
        else:
            obj = json.loads(text)
            flat = flatten(obj, cfg)
            if args.format == "json":
                indent = args.indent if args.indent > 0 else None
                json.dump(flat, sys.stdout, ensure_ascii=False, indent=indent)
                sys.stdout.write("\n")
            else:
                _emit_lines(flat, sys.stdout)
    except FileNotFoundError as e:
        print(f"jsonflat: {e}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"jsonflat: input is not valid JSON ({e.msg} at line {e.lineno})", file=sys.stderr)
        return 2
    except (ParseError, ValueError, TypeError) as e:
        print(f"jsonflat: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
