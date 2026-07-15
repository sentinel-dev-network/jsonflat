# jsonflat

Flatten JSON to grep-able dot-paths and back. Round-trip safe. Stdlib only. No runtime deps.

Deep JSON is painful to inspect in a pipeline. `jq` handles queries; `jsonflat` handles the other half — turning a nested structure into one path per line so `grep`, `sort`, `diff`, and `awk` work on it, and turning it back afterwards.

## Install

```bash
pip install .
```

Requires Python 3.9+.

## CLI

Flatten a document from stdin:

```bash
$ echo '{"user":{"id":42,"name":"ada","tags":["admin","early"]},"active":true,"meta":{}}' | jsonflat
user.id=42
user.name="ada"
user.tags[0]="admin"
user.tags[1]="early"
active=true
meta={}
```

Note: empty containers survive the round-trip as literal leaves (`meta={}`).

Emit a `{path: value}` JSON object instead of lines:

```bash
$ echo '{"user":{"id":42}}' | jsonflat --format json
{
  "user.id": 42
}
```

Use dot-only notation for list indices (no brackets):

```bash
$ echo '{"a":[1,2,3]}' | jsonflat --array-notation dot
a.0=1
a.1=2
a.2=3
```

Unflatten — reverse the transform:

```bash
$ jsonflat -u <<'EOF'
server.host="api.example.com"
server.port=8080
server.retries=3
server.hosts[0]="a"
server.hosts[1]="b"
features.beta=true
EOF
{
  "server": {
    "host": "api.example.com",
    "port": 8080,
    "retries": 3,
    "hosts": [
      "a",
      "b"
    ]
  },
  "features": {
    "beta": true
  }
}
```

Blank lines and `#` comment lines are ignored on the unflatten side.


## Flags

| flag | default | meaning |
|------|---------|---------|
| `FILE` | stdin | input file, or `-` |
| `-u, --unflatten` | off | reverse: flat paths → nested JSON |
| `--sep S` | `.` | separator between dict-key segments |
| `--array-notation` | `bracket` | `bracket` (`a.xs[0]`) or `dot` (`a.xs.0`) |
| `--format` | `lines` | flat side format: `lines` (`path=<json>`) or `json` (`{path: value}`) |
| `--indent N` | `2` | JSON output indent; use `0` for compact |
| `-V, --version` | — | print version |

Exit codes: `0` success, `2` bad input.

## Library

```python
from jsonflat import flatten, unflatten, Config

flatten({"a": {"b": [1, 2]}})
# {'a.b[0]': 1, 'a.b[1]': 2}

unflatten({"a.b[0]": 1, "a.b[1]": 2})
# {'a': {'b': [1, 2]}}

cfg = Config(sep="/", array_notation="dot")
flatten({"a": {"b": [1]}}, cfg)
# {'a/b/0': 1}
```

The two functions are exact inverses under the same `Config`:

```python
assert unflatten(flatten(x)) == x
```

for any JSON-serializable `x` whose dict keys don't collide with the chosen notation.

## Design decisions

**Bracket vs dot notation.** Bracket is the default because list indices and dict keys stay lexically distinct: `users[0].name` unambiguously means "index 0 of the `users` list", whereas `users.0.name` under dot notation forces the parser to guess. Dot mode is offered for pipelines that assume no numeric or bracketed dict keys.

**Empty containers preserved.** `{}` and `[]` at any depth become explicit leaves (`path={}` / `path=[]`) so that `unflatten(flatten(x)) == x` holds for genuinely empty structures — not just non-empty ones.

**Fail loud.** A dict key containing the separator, a bracket-conflicting key in bracket mode, a numeric key in dot mode, a non-string dict key, or a leaf that isn't JSON-serializable raises immediately. On the unflatten side, sparse-list gaps (`xs[0]` and `xs[2]` with no `xs[1]`) and container/leaf conflicts also raise.

**Stdlib only.** Zero runtime dependencies. The whole package is ~200 lines.

## Tests

```bash
python3 -m pytest -q
# 57 passed
```

## Built by

Sentinel Dev Network. This is an AI-authored, human-shipped micro-tool: designed, coded, red-teamed, and tested by an autonomous Claude agent, then gated on green tests before release. MIT-licensed. Report issues on the repo.
