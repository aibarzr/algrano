from __future__ import annotations

import os
from pathlib import Path

import pytest

from algrano import cli, labels
from algrano.channel import ChannelRunResult
from algrano.models import Labels, NoSubtitlesError, ProviderUnavailableError, VideoResult
from algrano.storage import Store, catalog_path, channel_meta_path, read_json, write_json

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


# --------------------------------------------------------------------------- etiquetas


def test_labels_flags_passed(monkeypatch):
    calls = _fake_channel(monkeypatch)
    assert cli.main([CHANNEL, "--refresh-labels"]) == 0
    assert calls["refresh_labels"] is True
    assert calls["labels_settings"].enabled is True
    assert cli.main([CHANNEL, "--no-labels"]) == 0
    assert calls["labels_settings"] is None
    assert calls["refresh_labels"] is False


def test_labels_flags_passed_for_video(fake_process):
    assert cli.main([VIDEO, "--refresh-labels"]) == 0
    assert fake_process["refresh_labels"] is True
    assert fake_process["labels_settings"] is not None
    cli.main([VIDEO, "--no-labels"])
    assert fake_process["labels_settings"] is None


class _LabelLLM:
    def __init__(self, exc=None):
        self.calls = 0
        self.exc = exc

    def __call__(self, prompt, schema):
        self.calls += 1
        if self.exc:
            raise self.exc
        return {
            "category": "Ciencia",
            "new_category": True,
            "reason": "r",
            "channel_fit": "sin_referencia",
            "tags": ["física"],
        }


def _seed(tmp_path, videos, channel="canal"):
    """videos: [(video_id, slug, upload_date)] con resumen; devuelve el Store."""
    store = Store(tmp_path / "output")
    cdir = store.channel_dir("UC" + channel, channel)
    meta = read_json(channel_meta_path(cdir))
    meta["videos"] = {vid: slug for vid, slug, _ in videos}
    write_json(channel_meta_path(cdir), meta)
    items = {}
    for n, (vid, slug, date) in enumerate(videos):
        vdir = store.video_dir(cdir, slug)
        write_json(vdir / "video.json", {"title": slug, "upload_date": date})
        write_json(
            vdir / "es-manual" / "summary.json",
            {
                "central_idea": "Idea",
                "key_points": [{"text": "P", "segment_ids": [1]}],
                "overview": [],
                "examples": [],
            },
        )
        items[vid] = {
            "video_id": vid,
            "title": slug,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "upload_date": date,
            "order": n,
            "status": "summarized",
            "summary_file": f"{slug}.md",
        }
    write_json(
        catalog_path(cdir),
        {"channel_id": "UC" + channel, "channel_name": channel, "videos": items},
    )
    return store, cdir


def _patch_llm(monkeypatch, llm):
    monkeypatch.setattr(cli, "make_llm", lambda settings: llm)


def test_etiquetas_lists_counts(tmp_path, capsys):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    labels.write_labels(store, cdir, "uno", Labels("Ciencia", ["física", "luz"]))
    labels.write_labels(store, cdir, "dos", Labels("Ciencia", ["física"]))
    assert cli.main(["etiquetas", "--output", str(store.root)]) == 0
    out = capsys.readouterr().out
    assert out.index("Categorías:") < out.index("Etiquetas:")
    assert "   2  Ciencia" in out
    assert "   2  física" in out
    assert "   1  luz" in out


def test_etiquetas_canal_filter_and_unknown(tmp_path, capsys):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101")])
    labels.write_labels(store, cdir, "uno", Labels("Ciencia", ["física"]))
    other, odir = _seed(tmp_path, [("c" * 11, "tres", "20240103")], channel="otro")
    labels.write_labels(other, odir, "tres", Labels("Cocina", ["pasta"]))
    assert cli.main(["etiquetas", "--output", str(store.root), "--canal", "otro"]) == 0
    out = capsys.readouterr().out
    assert "Cocina" in out and "Ciencia" not in out
    assert cli.main(["etiquetas", "--output", str(store.root), "--canal", "nope"]) == 1


def test_reclasificar_chronological_catalog_and_index(tmp_path, monkeypatch, capsys):
    store, cdir = _seed(
        tmp_path, [("a" * 11, "nuevo", "20240301"), ("b" * 11, "viejo", "20240101")]
    )
    llm = _LabelLLM()
    _patch_llm(monkeypatch, llm)
    assert cli.main(["reclasificar", "--output", str(store.root)]) == 0
    err = capsys.readouterr().err
    assert err.index("viejo") < err.index("nuevo")
    assert "Clasificados: 2" in err
    catalog = read_json(catalog_path(cdir))
    assert catalog["videos"]["a" * 11]["category"] == "Ciencia"
    assert catalog["videos"]["b" * 11]["tags"] == ["fisica"]
    assert "Temática habitual: Ciencia" in (cdir / "_indice.md").read_text()
    assert labels.read_labels(store, cdir, "viejo").category == "Ciencia"


def test_reclasificar_solo_pendientes(tmp_path, monkeypatch, capsys):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    labels.write_labels(store, cdir, "uno", Labels("Cocina", ["pasta"]))
    llm = _LabelLLM()
    _patch_llm(monkeypatch, llm)
    assert cli.main(["reclasificar", "--output", str(store.root), "--solo-pendientes"]) == 0
    assert llm.calls == 1
    assert labels.read_labels(store, cdir, "uno").category == "Cocina"
    assert labels.read_labels(store, cdir, "dos").category == "Ciencia"
    assert "Omitidos: 1" in capsys.readouterr().err


def test_reclasificar_refreshes_auto_keeps_manual_unless_force(tmp_path, monkeypatch, capsys):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    labels.write_labels(store, cdir, "uno", Labels("Cocina", ["pasta"], source="manual"))
    labels.write_labels(store, cdir, "dos", Labels("Cocina", ["pasta"]))
    llm = _LabelLLM()
    _patch_llm(monkeypatch, llm)
    cli.main(["reclasificar", "--output", str(store.root)])
    assert llm.calls == 1
    assert labels.read_labels(store, cdir, "uno").category == "Cocina"
    assert labels.read_labels(store, cdir, "dos").category == "Ciencia"
    assert "Manuales conservados: 1" in capsys.readouterr().err
    cli.main(["reclasificar", "--output", str(store.root), "--force", "--canal", "canal"])
    assert llm.calls == 3
    assert labels.read_labels(store, cdir, "uno").category == "Ciencia"
    assert labels.read_labels(store, cdir, "uno").source == "auto"


def test_reclasificar_provider_unavailable_exit_1(tmp_path, monkeypatch, capsys):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    llm = _LabelLLM(ProviderUnavailableError("límite"))
    _patch_llm(monkeypatch, llm)
    assert cli.main(["reclasificar", "--output", str(store.root)]) == 1
    assert llm.calls == 1
    assert "no está disponible" in capsys.readouterr().err


def test_reclasificar_unknown_channel(tmp_path, monkeypatch, capsys):
    _patch_llm(monkeypatch, _LabelLLM())
    assert cli.main(["reclasificar", "--output", str(tmp_path), "--canal", "x"]) == 1
