import io
import json
import subprocess
import sys
from contextlib import redirect_stdout, redirect_stderr

import pytest
from jsonflat.cli import main


def _run(argv, stdin_text=""):
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(stdin_text)
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


def test_flatten_stdin_lines():
    code, out, err = _run([], stdin_text='{"a": {"b": [1, 2]}}')
    assert code == 0
    lines = out.strip().splitlines()
    assert lines == ["a.b[0]=1", "a.b[1]=2"]
    assert err == ""


def test_flatten_json_format():
    code, out, _ = _run(["--format", "json"], stdin_text='{"a": 1}')
    assert code == 0
    assert json.loads(out) == {"a": 1}


def test_round_trip_cli():
    src = {"users": [{"id": 1, "tags": ["a"]}, {"id": 2, "tags": []}]}
    _, flat_out, _ = _run([], stdin_text=json.dumps(src))
    code, un_out, _ = _run(["-u"], stdin_text=flat_out)
    assert code == 0
    assert json.loads(un_out) == src


def test_round_trip_json_format():
    src = {"a": {"b": {}}, "c": [1, 2, [3]]}
    _, flat_out, _ = _run(["--format", "json"], stdin_text=json.dumps(src))
    code, un_out, _ = _run(["-u", "--format", "json"], stdin_text=flat_out)
    assert code == 0
    assert json.loads(un_out) == src


def test_dot_notation_cli():
    src = {"a": [1, 2]}
    _, flat_out, _ = _run(["--array-notation", "dot"], stdin_text=json.dumps(src))
    lines = flat_out.strip().splitlines()
    assert lines == ["a.0=1", "a.1=2"]
    code, un_out, _ = _run(["-u", "--array-notation", "dot"], stdin_text=flat_out)
    assert json.loads(un_out) == src


def test_custom_sep_cli():
    src = {"a": {"b": 1}}
    _, out, _ = _run(["--sep", "/"], stdin_text=json.dumps(src))
    assert out.strip() == "a/b=1"


def test_cli_reports_bad_json_to_stderr():
    code, out, err = _run([], stdin_text="{oops")
    assert code == 2
    assert out == ""
    assert "not valid JSON" in err


def test_cli_reports_key_conflict():
    code, _, err = _run([], stdin_text='{"a.b": 1}')
    assert code == 2
    assert "separator" in err


def test_cli_file_input(tmp_path):
    p = tmp_path / "in.json"
    p.write_text('{"a": [1, 2]}')
    code, out, _ = _run([str(p)])
    assert code == 0
    assert out.strip().splitlines() == ["a[0]=1", "a[1]=2"]


def test_cli_missing_file():
    code, _, err = _run(["/no/such/file/definitely_absent_9ac3.json"])
    assert code == 2
    assert "No such file" in err or "cannot" in err.lower() or "not" in err.lower()


def test_cli_ignores_blank_and_comment_lines():
    src_lines = "# a comment\n\na=1\n"
    code, out, _ = _run(["-u"], stdin_text=src_lines)
    assert code == 0
    assert json.loads(out) == {"a": 1}


def test_cli_rejects_duplicate_path():
    code, _, err = _run(["-u"], stdin_text="a=1\na=2\n")
    assert code == 2
    assert "duplicate" in err


def test_cli_entrypoint_end_to_end():
    """Exercise the installed console script via subprocess as smoke test."""
    r = subprocess.run(
        [sys.executable, "-m", "jsonflat"],
        input='{"a":{"b":[1,2]}}', text=True, capture_output=True, timeout=10,
    )
    assert r.returncode == 0
    assert set(r.stdout.strip().splitlines()) == {"a.b[0]=1", "a.b[1]=2"}
