import json
import subprocess
import sys
from pathlib import Path

import pytest

from algrano.codex import run_codex
from algrano.models import InvalidSummaryError, ProviderError, ProviderUnavailableError

SCHEMA = {"type": "object"}
FAKE = Path(__file__).parent / "fixtures" / "fake_codex.py"


def make_runner(response=None, returncode=0, stderr="", stdout="", exc=None, seen=None):
    def runner(cmd, **kwargs):
        if seen is not None:
            seen.append((cmd, kwargs))
        if exc:
            raise exc
        if response is not None:
            Path(cmd[cmd.index("-o") + 1]).write_text(response, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    return runner


def test_success_and_argv():
    seen = []
    out = run_codex(
        "hola", SCHEMA, model="gpt-x", runner=make_runner('{"a": 1}', seen=seen), timeout=5
    )
    assert out == {"a": 1}
    cmd, kw = seen[0]
    assert isinstance(cmd, list) and cmd[:2] == ["codex", "exec"]
    assert cmd[cmd.index("-s") + 1] == "read-only"
    for flag in ("--skip-git-repo-check", "--ephemeral", "--output-schema", "-o", "-C"):
        assert flag in cmd
    assert cmd[cmd.index("-m") + 1] == "gpt-x"
    assert cmd[-1] == "-"
    assert kw["input"] == "hola"
    assert kw["timeout"] == 5
    assert not kw.get("shell")
    assert kw["text"] and kw["capture_output"]


def test_no_model_flag_by_default():
    seen = []
    run_codex("x", SCHEMA, runner=make_runner("{}", seen=seen))
    assert "-m" not in seen[0][0]


def test_reasoning_effort_flag():
    seen = []
    run_codex("x", SCHEMA, reasoning_effort="high", runner=make_runner("{}", seen=seen))
    cmd = seen[0][0]
    assert cmd[cmd.index("-c") + 1] == 'model_reasoning_effort="high"'
    assert cmd[-1] == "-"


def test_no_reasoning_effort_by_default():
    seen = []
    run_codex("x", SCHEMA, runner=make_runner("{}", seen=seen))
    assert "-c" not in seen[0][0]


def test_usage_limit_is_unavailable():
    with pytest.raises(ProviderUnavailableError, match="usage limit"):
        run_codex("x", SCHEMA, runner=make_runner(returncode=1, stderr="You hit your usage limit"))


def test_generic_failure():
    with pytest.raises(ProviderError, match="boom") as ei:
        run_codex("x", SCHEMA, runner=make_runner(returncode=1, stderr="boom"))
    assert not isinstance(ei.value, ProviderUnavailableError)


def test_stderr_truncated():
    with pytest.raises(ProviderError) as ei:
        run_codex("x", SCHEMA, runner=make_runner(returncode=1, stderr="y" * 5000))
    assert len(str(ei.value)) < 700


def test_timeout():
    exc = subprocess.TimeoutExpired("codex", 1)
    with pytest.raises(ProviderError) as ei:
        run_codex("x", SCHEMA, runner=make_runner(exc=exc))
    assert not isinstance(ei.value, ProviderUnavailableError)


def test_binary_missing():
    with pytest.raises(ProviderUnavailableError):
        run_codex("x", SCHEMA, runner=make_runner(exc=FileNotFoundError()))


def test_invalid_json():
    with pytest.raises(InvalidSummaryError):
        run_codex("x", SCHEMA, runner=make_runner("no json"))


def test_missing_or_empty_output():
    with pytest.raises(ProviderError):
        run_codex("x", SCHEMA, runner=make_runner(None))
    with pytest.raises(ProviderError):
        run_codex("x", SCHEMA, runner=make_runner("  "))


@pytest.fixture
def wrapper(tmp_path):
    script = tmp_path / "codex"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
    script.chmod(0o755)
    return str(script)


def test_real_subprocess(wrapper, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_RESPONSE", json.dumps({"ok": True}))
    assert run_codex("prompt", SCHEMA, codex_bin=wrapper) == {"ok": True}


def test_real_subprocess_failure(wrapper, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_EXIT", "1")
    monkeypatch.setenv("FAKE_CODEX_STDERR", "429 Too Many Requests")
    with pytest.raises(ProviderUnavailableError):
        run_codex("prompt", SCHEMA, codex_bin=wrapper)
