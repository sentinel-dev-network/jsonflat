"""Flatten JSON to leaf-only path->value mapping, and inverse.

Design goals:
    * Round-trip safe: ``unflatten(flatten(x)) == x`` for any JSON-
      serializable ``x`` under a given Config.
    * Empty containers preserved: ``{}`` and ``[]`` at any depth
      survive the round-trip.
    * Ambiguity killed at the source: bracket notation (default) makes
      list indices lexically distinct from dict keys; dot notation is
      offered for pipelines that already assume no numeric dict keys.
    * Explicit failure on invalid input rather than silent corruption.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Union

JsonValue = Union[str, int, float, bool, None, list, dict]

_BRACKET_SEG = re.compile(r"^([^\[\]]*)((?:\[\d+\])*)$")
_BRACKET_IDX = re.compile(r"\[(\d+)\]")


class ParseError(ValueError):
    """Raised when a flattened path is malformed or inconsistent."""


@dataclass(frozen=True)
class Config:
    """Flattening options. Both ``flatten`` and ``unflatten`` must be
    called with the same Config for round-trip guarantees to hold.

    Attributes:
        sep: separator string between dict-key segments (default ".").
        array_notation: "bracket" (default) writes list indices as
            ``[N]`` appended to the previous segment; "dot" writes
            indices as bare integers joined by ``sep``.
    """
    sep: str = "."
    array_notation: str = "bracket"

    def __post_init__(self) -> None:
        if not isinstance(self.sep, str) or not self.sep:
            raise ValueError("sep must be a non-empty string")
        if self.array_notation not in ("bracket", "dot"):
            raise ValueError("array_notation must be 'bracket' or 'dot'")
        if self.array_notation == "bracket":
            if "[" in self.sep or "]" in self.sep:
                raise ValueError("sep cannot contain '[' or ']' with bracket notation")


def _check_key(key: str, cfg: Config) -> None:
    if not isinstance(key, str):
        raise TypeError(f"dict keys must be str, got {type(key).__name__}")
    if key == "":
        raise ValueError("empty dict keys are not supported")
    if cfg.sep in key:
        raise ValueError(f"dict key {key!r} contains separator {cfg.sep!r}")
    if cfg.array_notation == "bracket":
        if "[" in key or "]" in key:
            raise ValueError(f"dict key {key!r} contains bracket, conflicts with array notation")
    else:  # dot notation
        if key.isdigit():
            raise ValueError(
                f"dict key {key!r} is all-digits, ambiguous with array index under dot notation"
            )


def flatten(obj: JsonValue, config: Config | None = None) -> dict[str, Any]:
    """Flatten a JSON-like structure into ``{path: leaf}``.

    Leaves are scalars (str/int/float/bool/None) and *empty* containers
    (``{}`` / ``[]``); non-empty containers are recursed into. The empty
    string ``""`` is used as the path for a bare-root value.
    """
    cfg = config or Config()
    out: dict[str, Any] = {}
    _walk(obj, "", out, cfg)
    return out


def _walk(node: Any, prefix: str, out: dict[str, Any], cfg: Config) -> None:
    if isinstance(node, dict):
        if not node:
            out[prefix] = {}
            return
        for k, v in node.items():
            _check_key(k, cfg)
            child = k if not prefix else f"{prefix}{cfg.sep}{k}"
            _walk(v, child, out, cfg)
    elif isinstance(node, list):
        if not node:
            out[prefix] = []
            return
        for i, v in enumerate(node):
            if cfg.array_notation == "bracket":
                child = f"{prefix}[{i}]"  # legal even when prefix == ""
            else:
                child = str(i) if not prefix else f"{prefix}{cfg.sep}{i}"
            _walk(v, child, out, cfg)
    else:
        # Scalars including bool/int/float/str/None. Reject other types
        # to keep flatten/unflatten JSON-honest.
        if not isinstance(node, (str, int, float, bool, type(None))):
            raise TypeError(f"non-JSON leaf type: {type(node).__name__}")
        out[prefix] = node


class _Undecided:
    """Placeholder for a container whose concrete type isn't known yet."""
    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "<Undecided>"


_UNDECIDED = _Undecided()


def unflatten(mapping: Mapping[str, Any], config: Config | None = None) -> JsonValue:
    """Inverse of :func:`flatten`.

    Raises ``ParseError`` if the mapping's paths are malformed, conflict
    (same prefix demands both dict and list), or leave gaps in a list.
    """
    cfg = config or Config()
    if not mapping:
        return {}
    if list(mapping.keys()) == [""]:
        # Bare-root value: could be scalar, empty container, or a
        # pre-flattened empty structure — return as-is.
        return mapping[""]

    root: Any = _UNDECIDED
    for path, value in mapping.items():
        if path == "":
            raise ParseError("empty path only valid as sole key in mapping")
        tokens = _tokenize(path, cfg)
        root = _insert(root, tokens, value)
    return _finalize(root)


def _tokenize(path: str, cfg: Config) -> list[tuple[str, Any]]:
    """Split a flat path into ordered (kind, key) tokens.

    kind is ``'key'`` (dict key, str) or ``'idx'`` (list index, int).
    """
    tokens: list[tuple[str, Any]] = []
    if cfg.array_notation == "bracket":
        segments = path.split(cfg.sep)
        for seg_i, segment in enumerate(segments):
            m = _BRACKET_SEG.match(segment)
            if not m:
                raise ParseError(f"malformed path segment {segment!r} in {path!r}")
            key, brackets = m.group(1), m.group(2)
            if key:
                tokens.append(("key", key))
            elif seg_i > 0:
                # e.g. "a..b" or "a.[0]" (leading bracket after sep with no key)
                # Only allowed for the very first segment (root list index).
                if not brackets:
                    raise ParseError(f"empty segment in path {path!r}")
                # a segment like "[0]" after "." is disallowed — list index
                # must attach to the preceding segment.
                raise ParseError(
                    f"stray bracket segment {segment!r} in {path!r}; "
                    "list indices attach to the preceding key"
                )
            for idx_str in _BRACKET_IDX.findall(brackets):
                tokens.append(("idx", int(idx_str)))
    else:  # dot notation
        for segment in path.split(cfg.sep):
            if segment == "":
                raise ParseError(f"empty segment in path {path!r}")
            if segment.isdigit():
                tokens.append(("idx", int(segment)))
            else:
                tokens.append(("key", segment))
    if not tokens:
        raise ParseError(f"path {path!r} produced no tokens")
    return tokens


def _insert(node: Any, tokens: list[tuple[str, Any]], value: Any) -> Any:
    if not tokens:
        # Assigning a scalar or empty-container leaf at this path.
        if isinstance(node, (dict, list)) and not isinstance(node, _Undecided):
            # Attempted to overwrite an in-progress container with a leaf.
            if node != value:  # allow identical empty-container leaves
                raise ParseError("path conflict: leaf collides with container")
        return value
    kind, key = tokens[0]
    rest = tokens[1:]
    if kind == "key":
        if isinstance(node, _Undecided):
            node = {}
        if not isinstance(node, dict):
            raise ParseError(f"path conflict: expected dict, got {type(node).__name__}")
        node[key] = _insert(node.get(key, _UNDECIDED), rest, value)
    else:  # idx
        if isinstance(node, _Undecided):
            node = []
        if not isinstance(node, list):
            raise ParseError(f"path conflict: expected list, got {type(node).__name__}")
        while len(node) <= key:
            node.append(_UNDECIDED)
        node[key] = _insert(node[key], rest, value)
    return node


def _finalize(node: Any) -> Any:
    if isinstance(node, _Undecided):
        raise ParseError("gap in list indices — sparse array not representable in JSON")
    if isinstance(node, dict):
        return {k: _finalize(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_finalize(v) for v in node]
    return node
