import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from algrano.config import HarnessSettings, Settings
from algrano.harnesses import HARNESSES, get_harness, make_llm, run_harness
from algrano.harnesses.codex import CodexHarness, run_codex
from algrano.models import ConfigError, InvalidSummaryError, ProviderError, ProviderUnavailableError

SCHEMA = {"type": "object"}
FAKE = Path(__file__).parent / "fixtures" / "fake_harness.py"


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
    monkeypatch.setenv("FAKE_HARNESS_RESPONSE", json.dumps({"ok": True}))
    assert run_codex("prompt", SCHEMA, codex_bin=wrapper) == {"ok": True}


def test_real_subprocess_failure(wrapper, monkeypatch):
    monkeypatch.setenv("FAKE_HARNESS_EXIT", "1")
    monkeypatch.setenv("FAKE_HARNESS_STDERR", "429 Too Many Requests")
    with pytest.raises(ProviderUnavailableError):
        run_codex("prompt", SCHEMA, codex_bin=wrapper)


def test_label_in_messages():
    with pytest.raises(ProviderError, match="Codex terminó con código 3"):
        run_codex("x", SCHEMA, runner=make_runner(returncode=3, stderr="boom"))


def test_cwd_is_tempdir_and_stdin_from_invocation():
    seen = []
    run_codex("hola", SCHEMA, runner=make_runner("{}", seen=seen))
    cmd, kw = seen[0]
    assert str(kw["cwd"]) == cmd[cmd.index("-C") + 1]


def test_extra_unavailable_markers():
    class Extra(CodexHarness):
        extra_unavailable_markers = ("sesión caducada",)

    with pytest.raises(ProviderUnavailableError):
        run_harness(
            Extra(), "x", SCHEMA, runner=make_runner(returncode=1, stderr="Sesión caducada")
        )


def test_non_object_json():
    with pytest.raises(InvalidSummaryError):
        run_codex("x", SCHEMA, runner=make_runner("[1]"))


def test_registry():
    assert list(HARNESSES) == ["codex", "claude", "antigravity"]
    assert get_harness("claude").label == "Claude Code"
    assert get_harness("antigravity").default_bin == "agy"
    assert get_harness("claude").efforts == ("low", "medium", "high", "xhigh", "max")
    with pytest.raises(ConfigError):
        get_harness("cursor")


def test_make_llm_uses_active_settings(monkeypatch):
    seen = {}

    def fake_run(harness, prompt, schema, **kw):
        seen.update(harness=harness.name, prompt=prompt, **kw)
        return {}

    monkeypatch.setattr("algrano.harnesses.run_harness", fake_run)
    settings = Settings().override(model="m", reasoning_effort="low", timeout=7)
    make_llm(settings)("p", SCHEMA)
    assert seen == {
        "harness": "codex",
        "prompt": "p",
        "timeout": 7,
        "bin": "codex",
        "model": "m",
        "reasoning_effort": "low",
    }


# --- Claude Code y Antigravity ---

FIX = Path(__file__).parent / "fixtures"
CLAUDE = get_harness("claude")
AGY = get_harness("antigravity")


def cp(stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def fixed_runner(stdout="", returncode=0, stderr="", seen=None, exc=None):
    def runner(cmd, **kwargs):
        if seen is not None:
            seen.append((cmd, kwargs))
        if exc:
            raise exc
        return cp(stdout, returncode, stderr)

    return runner


def fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_claude_command_and_stdin():
    seen = []
    schema = {"type": "object", "x": 1}
    out = run_harness(
        CLAUDE, "hola", schema, runner=fixed_runner(fixture("claude_ok.json"), seen=seen)
    )
    assert out == {"answer": "hola", "n": 3}
    cmd, kw = seen[0]
    assert cmd[:4] == ["claude", "-p", "--output-format", "json"]
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == schema
    assert cmd[cmd.index("--tools") + 1] == ""
    for flag in ("--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
        assert flag in cmd
    assert "--model" not in cmd and "--effort" not in cmd
    assert "hola" not in cmd
    assert kw["input"] == "hola"
    assert str(kw["cwd"]).startswith(str(Path(kw["cwd"]).parent))


def test_claude_model_and_effort():
    seen = []
    run_harness(
        CLAUDE,
        "x",
        SCHEMA,
        model="opus",
        reasoning_effort="max",
        bin="/x/claude",
        runner=fixed_runner(fixture("claude_ok.json"), seen=seen),
    )
    cmd = seen[0][0]
    assert cmd[0] == "/x/claude"
    assert cmd[cmd.index("--model") + 1] == "opus"
    assert cmd[cmd.index("--effort") + 1] == "max"


def test_claude_error_fixture_message_and_class():
    with pytest.raises(ProviderError, match="issue with the selected model") as ei:
        run_harness(
            CLAUDE,
            "x",
            SCHEMA,
            runner=fixed_runner(
                fixture("claude_error.json"), 1, "[claude-code:unrecognized_model]"
            ),
        )
    assert not isinstance(ei.value, ProviderUnavailableError)
    assert "duration_api_ms" not in str(ei.value)


def test_claude_is_error_with_exit_zero():
    out = json.dumps({"is_error": True, "result": "boom", "api_error_status": 500})
    with pytest.raises(ProviderError, match="boom") as ei:
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out))
    assert not isinstance(ei.value, ProviderUnavailableError)
    out = json.dumps({"is_error": True, "result": "You hit your limit"})
    with pytest.raises(ProviderUnavailableError):
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out))


@pytest.mark.parametrize("status", [401, 403, 429, 529])
def test_claude_unavailable_by_status(status):
    out = json.dumps({"is_error": True, "result": "algo raro", "api_error_status": status})
    with pytest.raises(ProviderUnavailableError):
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out, 1))


@pytest.mark.parametrize(
    "text",
    ["Credit balance is too low", "Invalid API key · Please run /login", "usage limit reached"],
)
def test_claude_unavailable_by_marker(text):
    out = json.dumps({"is_error": True, "result": text, "api_error_status": None})
    with pytest.raises(ProviderUnavailableError):
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out, 1))


def test_claude_uuid_with_401_is_not_unavailable():
    out = json.dumps(
        {
            "is_error": True,
            "result": "fallo normal",
            "api_error_status": 400,
            "session_id": "401429aa-4012-4429-9401-429401429401",
            "total_cost_usd": 0.0429,
        }
    )
    with pytest.raises(ProviderError) as ei:
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out, 1))
    assert not isinstance(ei.value, ProviderUnavailableError)


def test_claude_non_json_stdout():
    with pytest.raises(ProviderError, match="no devolvió JSON") as ei:
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner("texto plano"))
    assert not isinstance(ei.value, ProviderUnavailableError)


def test_claude_falls_back_to_result_text():
    out = json.dumps({"is_error": False, "result": '{"a": 2}'})
    assert run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out)) == {"a": 2}
    out = json.dumps({"is_error": False, "result": "no json"})
    with pytest.raises(InvalidSummaryError):
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner(out))


def test_claude_nonjson_failure_uses_stderr():
    with pytest.raises(ProviderUnavailableError):
        run_harness(CLAUDE, "x", SCHEMA, runner=fixed_runner("", 1, "Please run /login"))


def test_agy_command_argv_and_schema_path():
    seen = []
    out = run_harness(
        AGY, "hola mundo", SCHEMA, runner=fixed_runner(fixture("agy_ok.json"), seen=seen)
    )
    assert out == {"answer": "hola", "n": 3}
    cmd, kw = seen[0]
    assert cmd[:2] == ["agy", "--print=hola mundo"]
    assert "hola mundo" not in cmd[2:]
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--json-schema") + 1].endswith("schema.json")
    assert cmd[cmd.index("--mode") + 1] == "plan"
    assert "--disable-slash-commands" in cmd
    assert "--model" not in cmd and "--effort" not in cmd
    assert kw["input"] is None


def test_agy_model_and_effort():
    seen = []
    run_harness(
        AGY,
        "x",
        SCHEMA,
        model="m",
        reasoning_effort="low",
        runner=fixed_runner(fixture("agy_ok.json"), seen=seen),
    )
    cmd = seen[0][0]
    assert cmd[cmd.index("--model") + 1] == "m"
    assert cmd[cmd.index("--effort") + 1] == "low"


def test_agy_error_fixture():
    with pytest.raises(ProviderError, match="invalid model selection") as ei:
        run_harness(
            AGY,
            "x",
            SCHEMA,
            runner=fixed_runner(fixture("agy_error.json"), 1, "error: invalid model selection"),
        )
    assert not isinstance(ei.value, ProviderUnavailableError)
    assert "conversation_id" not in str(ei.value)


def test_agy_status_error_with_exit_zero():
    out = json.dumps({"status": "ERROR", "response": "", "error": "algo falló"})
    with pytest.raises(ProviderError, match="algo falló") as ei:
        run_harness(AGY, "x", SCHEMA, runner=fixed_runner(out))
    assert not isinstance(ei.value, ProviderUnavailableError)
    out = json.dumps({"status": "ERROR", "error": "RESOURCE_EXHAUSTED: cuota"})
    with pytest.raises(ProviderUnavailableError):
        run_harness(AGY, "x", SCHEMA, runner=fixed_runner(out))


@pytest.mark.parametrize(
    "text",
    ["quota exceeded", "Not signed in", "UNAUTHENTICATED", "PERMISSION_DENIED", "rate limit"],
)
def test_agy_unavailable_by_marker(text):
    out = json.dumps({"status": "ERROR", "error": text})
    with pytest.raises(ProviderUnavailableError):
        run_harness(AGY, "x", SCHEMA, runner=fixed_runner(out, 1))


def test_agy_uuid_with_429_is_not_unavailable():
    out = json.dumps(
        {
            "conversation_id": "429401aa-4294-4401-9429-401429401429",
            "status": "ERROR",
            "error": "fallo normal",
            "usage": {"total_tokens": 4291},
        }
    )
    with pytest.raises(ProviderError) as ei:
        run_harness(AGY, "x", SCHEMA, runner=fixed_runner(out, 1))
    assert not isinstance(ei.value, ProviderUnavailableError)


def test_agy_non_json_and_response_fallback():
    with pytest.raises(ProviderError, match="no devolvió JSON"):
        run_harness(AGY, "x", SCHEMA, runner=fixed_runner("basura"))
    out = json.dumps({"status": "SUCCESS", "response": '{"a": 3}\n'})
    assert run_harness(AGY, "x", SCHEMA, runner=fixed_runner(out)) == {"a": 3}


@pytest.mark.parametrize("name,label", [("claude", "Claude Code"), ("antigravity", "Antigravity")])
def test_binary_missing_label(name, label):
    with pytest.raises(ProviderUnavailableError, match=label):
        run_harness(get_harness(name), "x", SCHEMA, runner=fixed_runner(exc=FileNotFoundError()))


@pytest.mark.parametrize("name,binname", [("claude", "claude"), ("antigravity", "agy")])
def test_real_subprocess_other_harnesses(tmp_path, monkeypatch, name, binname):
    script = tmp_path / binname
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
    script.chmod(0o755)
    monkeypatch.setenv("FAKE_HARNESS_RESPONSE", json.dumps({"ok": True}))
    out = run_harness(get_harness(name), "prompt", SCHEMA, bin=str(script))
    assert out == {"ok": True}
    monkeypatch.setenv("FAKE_HARNESS_EXIT", "1")
    monkeypatch.setenv("FAKE_HARNESS_STDERR", "boom")
    with pytest.raises(ProviderError, match="boom"):
        run_harness(get_harness(name), "prompt", SCHEMA, bin=str(script))


@pytest.mark.parametrize("name,binname", [("claude", "claude"), ("antigravity", "agy")])
def test_make_llm_real_harness(tmp_path, monkeypatch, name, binname):
    script = tmp_path / binname
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
    script.chmod(0o755)
    monkeypatch.setenv("FAKE_HARNESS_RESPONSE", json.dumps({"v": 1}))
    settings = replace(
        Settings().override(harness=name), harnesses={name: HarnessSettings(bin=str(script))}
    )
    assert make_llm(settings)("p", SCHEMA) == {"v": 1}
