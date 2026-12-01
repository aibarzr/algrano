from __future__ import annotations

import pytest

from algrano import cli
from algrano.models import NoSubtitlesError, VideoResult

VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
CHANNEL = "https://www.youtube.com/@canal"


@pytest.fixture
def fake_process(monkeypatch):
    calls = {}

    def fake(url, **kw):
        calls["url"] = url
        calls.update(kw)
        kw["log"]("Pista: es-manual")
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="output/c/v.md")

    monkeypatch.setattr(cli, "process_video", fake)
    monkeypatch.setattr(cli, "default_llm", lambda timeout, model: ("llm", timeout, model))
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
    assert fake_process["llm"] == ("llm", 30.0, "m")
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


def test_channel_not_available(capsys):
    assert cli.main([CHANNEL, "--limit", "5"]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "El procesamiento de canales aún no está disponible." in err


def test_invalid_url(capsys):
    assert cli.main(["https://example.com/x"]) == 1
    assert "algrano: error:" in capsys.readouterr().err


def test_bad_limit():
    with pytest.raises(SystemExit) as exc:
        cli.main([VIDEO, "--limit", "0"])
    assert exc.value.code == 2
