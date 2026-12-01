from __future__ import annotations

import os
from pathlib import Path

import pytest

from algrano import cli
from algrano.channel import ChannelRunResult
from algrano.models import NoSubtitlesError, VideoResult

VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
CHANNEL = "https://www.youtube.com/@canal"


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Aísla los tests del algrano.toml, .env y variables ALGRANO_* reales."""
    monkeypatch.chdir(tmp_path)
    for var in list(os.environ):
        if var.startswith("ALGRANO_"):
            monkeypatch.delenv(var)


def _fake_make_llm(settings):
    a = settings.active()
    return ("llm", a.harness, a.timeout, a.model, a.reasoning_effort, a.bin)


@pytest.fixture
def fake_process(monkeypatch):
    calls = {}

    def fake(url, **kw):
        calls["url"] = url
        calls.update(kw)
        kw["log"]("Pista: es-manual")
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="output/c/v.md")

    monkeypatch.setattr(cli, "process_video", fake)
    monkeypatch.setattr(cli, "make_llm", _fake_make_llm)
    return calls


def test_video_ok(fake_process, capsys):
    code = cli.main(
        [VIDEO, "--lang", "en", "--refresh-summary", "--timeout", "30", "--codex-model", "m"]
    )
    out, err = capsys.readouterr()
    assert code == 0
    assert out == "output/c/v.md\n"
    assert "algrano: Pista: es-manual" in err
    assert fake_process["lang"] == "en"
    assert fake_process["refresh_summary"] is True
    assert fake_process["llm"] == ("llm", "codex", 30.0, "m", None, "codex")
    assert str(fake_process["store"].root) == "output"


def test_limit_warning_for_video(fake_process, capsys):
    assert cli.main([VIDEO, "--limit", "3"]) == 0
    out, err = capsys.readouterr()
    assert out == "output/c/v.md\n"
    assert "--limit" in err


def test_error_exit_1(monkeypatch, capsys):
    def boom(url, **kw):
        raise NoSubtitlesError("Idiomas disponibles: fr.", ["fr"])

    monkeypatch.setattr(cli, "process_video", boom)
    assert cli.main([VIDEO]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "algrano: error: Idiomas disponibles: fr." in err


def test_interrupt_130(monkeypatch, capsys):
    def boom(url, **kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "process_video", boom)
    assert cli.main([VIDEO]) == 130
    assert capsys.readouterr().out == ""


def _fake_channel(monkeypatch, **overrides):
    calls = {}

    def fake(url, **kw):
        calls["url"] = url
        calls.update(kw)
        kw["log"]("[1/1] t")
        return ChannelRunResult(
            summarized=7,
            no_subtitles=2,
            failed=1,
            index_path=Path("output/c/_indice.md"),
            **overrides,
        )

    monkeypatch.setattr(cli, "process_channel", fake)
    monkeypatch.setattr(cli, "make_llm", _fake_make_llm)
    return calls


def test_channel_ok(monkeypatch, capsys):
    calls = _fake_channel(monkeypatch)
    assert cli.main([CHANNEL, "--limit", "5", "--lang", "en", "--refresh-summary"]) == 0
    out, err = capsys.readouterr()
    assert out == "output/c/_indice.md\n"
    assert "Resumidos: 7 · Sin subtítulos: 2 · Fallidos: 1 · Pendientes: 0" in err
    assert "algrano: [1/1] t" in err
    assert calls["limit"] == 5
    assert calls["lang"] == "en"
    assert calls["refresh_summary"] is True
    assert str(calls["store"].root) == "output"


def test_channel_stopped_by_provider(monkeypatch, capsys):
    _fake_channel(monkeypatch, stopped_by_provider=True)
    assert cli.main([CHANNEL]) == 1
    out, err = capsys.readouterr()
    assert out == "output/c/_indice.md\n"
    assert "vuelve a ejecutar más tarde" in err


def test_invalid_url(capsys):
    assert cli.main(["https://example.com/x"]) == 1
    assert "algrano: error:" in capsys.readouterr().err


def test_bad_limit():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--limit", "0"])
    assert exc.value.code == 2


def test_config_file_and_flag(fake_process, tmp_path):
    (tmp_path / "algrano.toml").write_text(
        '[codex]\nmodel = "m1"\nreasoning_effort = "high"\n', encoding="utf-8"
    )
    assert cli.main([VIDEO, "--reasoning-effort", "low"]) == 0
    assert fake_process["llm"] == ("llm", "codex", 600, "m1", "low", "codex")


def test_reasoning_alias(fake_process):
    assert cli.main([VIDEO, "--reasoning", "xhigh", "--model", "z"]) == 0
    assert fake_process["llm"] == ("llm", "codex", 600, "z", "xhigh", "codex")


def test_explicit_config_path(fake_process, tmp_path):
    path = tmp_path / "x.toml"
    path.write_text("[codex]\ntimeout = 5\n", encoding="utf-8")
    assert cli.main([VIDEO, "--config", str(path)]) == 0
    assert fake_process["llm"] == ("llm", "codex", 5, None, None, "codex")


def test_invalid_config_exit_1(fake_process, tmp_path, capsys):
    (tmp_path / "algrano.toml").write_text("[codex]\nfoo = 1\n", encoding="utf-8")
    assert cli.main([VIDEO]) == 1
    assert "algrano: error:" in capsys.readouterr().err


def test_bad_reasoning_effort():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--reasoning-effort", "bogus"])
    assert exc.value.code == 2


def test_bad_timeout():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--timeout", "0"])
    assert exc.value.code == 2


def test_logs_effective_settings(fake_process, capsys):
    cli.main([VIDEO, "--model", "m"])
    err = capsys.readouterr().err
    assert "algrano: Harness: Codex · Modelo: m · Razonamiento: por defecto de Codex" in err


def test_harness_flag(fake_process, capsys):
    assert cli.main([VIDEO, "--harness", "claude", "--model", "opus", "--reasoning", "max"]) == 0
    assert fake_process["llm"] == ("llm", "claude", 600, "opus", "max", "claude")
    err = capsys.readouterr().err
    assert "Harness: Claude Code · Modelo: opus · Razonamiento: max" in err
    cli.main([VIDEO, "--harness", "antigravity"])
    assert "Modelo: por defecto de Antigravity" in capsys.readouterr().err


def test_harness_from_config_and_flag_wins(fake_process, tmp_path):
    (tmp_path / "algrano.toml").write_text(
        'harness = "claude"\n[claude]\nmodel = "c"\n[codex]\nmodel = "x"\n', encoding="utf-8"
    )
    assert cli.main([VIDEO]) == 0
    assert fake_process["llm"][1:4] == ("claude", 600, "c")
    assert cli.main([VIDEO, "--harness", "codex"]) == 0
    assert fake_process["llm"][1:4] == ("codex", 600, "x")


def test_unknown_harness_flag():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--harness", "cursor"])
    assert exc.value.code == 2


def test_effort_flag_rejects_unknown_level():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--reasoning-effort", "minimal"])
    assert exc.value.code == 2


def test_effort_invalid_in_env_exit_1(fake_process, capsys, monkeypatch):
    monkeypatch.setenv("ALGRANO_CLAUDE_REASONING_EFFORT", "minimal")
    assert cli.main([VIDEO, "--harness", "claude"]) == 1
    assert "claude no admite 'minimal'" in capsys.readouterr().err


def test_legacy_env_warning_printed(fake_process, monkeypatch, capsys):
    monkeypatch.setenv("ALGRANO_MODEL", "old")
    assert cli.main([VIDEO]) == 0
    out, err = capsys.readouterr()
    assert "algrano: aviso: ALGRANO_MODEL está obsoleta; usa ALGRANO_CODEX_MODEL." in err
    assert fake_process["llm"][3] == "old"


def test_channel_stopped_uses_harness_label(monkeypatch, capsys):
    _fake_channel(monkeypatch, stopped_by_provider=True)
    assert cli.main([CHANNEL, "--harness", "claude"]) == 1
    assert "Claude Code no está disponible" in capsys.readouterr().err
