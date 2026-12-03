from __future__ import annotations

import os
import tomllib

import pytest
from fastapi.testclient import TestClient

from algrano.models import ConfigError
from algrano.web.app import create_app
from algrano.web.config_io import dump_toml, read_config, save_config

FIELDS = [
    "harness",
    "timeout",
    *[
        f"{h}.{k}"
        for h in ("codex", "claude", "antigravity")
        for k in ("model", "reasoning_effort", "timeout", "bin")
    ],
]


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Aísla los tests del algrano.toml, .env y variables ALGRANO_* reales."""
    monkeypatch.chdir(tmp_path)
    for var in list(os.environ):
        if var.startswith("ALGRANO_"):
            monkeypatch.delenv(var)


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "algrano.toml"


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "output", tmp_path / "algrano.toml")
    # Host localhost: el middleware solo acepta peticiones POST desde localhost.
    return TestClient(app, base_url="http://localhost")


def _form(**overrides) -> dict[str, str]:
    data = dict.fromkeys(FIELDS, "")
    data.update(overrides)
    return data


def test_dump_roundtrip_with_escapes():
    data = {
        "harness": 'cla"ude\\x',
        "timeout": 600.5,
        "codex": {
            "model": 'a "b" \\ c\n\tline\x01',
            "reasoning_effort": "high",
            "timeout": 30,
        },
        "claude": {"bin": "/opt/my bin/claude"},
    }
    text = dump_toml(data)
    assert text.splitlines()[0].startswith("# Generado por la interfaz web")
    assert tomllib.loads(text) == data


def test_dump_omits_none_and_empty_values():
    text = dump_toml({"harness": "codex", "timeout": None, "codex": {"model": "", "bin": None}})
    assert tomllib.loads(text) == {"harness": "codex"}
    assert "[codex]" not in text


def test_save_rejects_invalid_effort_and_keeps_original(config_path):
    original = 'harness = "codex"\n\n[claude]\nmodel = "sonnet"\n'
    config_path.write_text(original, encoding="utf-8")

    with pytest.raises(ConfigError, match="no admite"):
        save_config(config_path, {"claude": {"reasoning_effort": "ultra"}})

    assert config_path.read_text(encoding="utf-8") == original
    assert not config_path.with_name("algrano.toml.bak").exists()
    assert sorted(p.name for p in config_path.parent.iterdir()) == ["algrano.toml"]


def test_save_creates_backup_of_previous_file(config_path):
    config_path.write_text('harness = "codex"\n', encoding="utf-8")

    save_config(config_path, {"harness": "claude"})

    backup = config_path.with_name("algrano.toml.bak")
    assert backup.read_text(encoding="utf-8") == 'harness = "codex"\n'
    assert read_config(config_path) == {"harness": "claude"}
    assert sorted(p.name for p in config_path.parent.iterdir()) == [
        "algrano.toml",
        "algrano.toml.bak",
    ]


def test_save_new_file_has_no_backup(config_path):
    save_config(config_path, {"timeout": 120})

    assert read_config(config_path) == {"timeout": 120}
    assert not config_path.with_name("algrano.toml.bak").exists()


def test_get_shows_effective_values_and_origins(client, config_path, monkeypatch):
    config_path.write_text(
        'harness = "claude"\n\n[codex]\nmodel = "gpt-file"\n\n'
        '[claude]\nreasoning_effort = "high"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ALGRANO_CODEX_MODEL", "env-model")

    response = client.get("/ajustes")

    assert response.status_code == 200
    html = response.text
    assert "env-model" in html
    assert "ALGRANO_CODEX_MODEL" in html
    assert "Controlado por variable de entorno" in html
    assert html.count("Controlado por") == 1
    assert "Ejecutable encontrado (no comprueba la sesión ni la cuota)" in html or (
        "Ejecutable no encontrado" in html
    )
    assert 'action="/ajustes"' in html


def test_get_with_invalid_config_shows_error_and_raw_form(client, config_path):
    config_path.write_text(
        '[codex]\nmodel = "gpt-raw"\nreasoning_effort = "ultra"\n', encoding="utf-8"
    )

    response = client.get("/ajustes")

    assert response.status_code == 200
    assert 'class="callout callout-error"' in response.text
    assert 'value="gpt-raw"' in response.text


def test_post_success_saves_and_redirects(client, config_path):
    response = client.post(
        "/ajustes",
        data=_form(
            harness="claude",
            timeout="900",
            **{"codex.model": "m1", "codex.reasoning_effort": "high", "claude.timeout": "1,5"},
        ),
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/ajustes?ok=1"
    assert read_config(config_path) == {
        "harness": "claude",
        "timeout": 900,
        "codex": {"model": "m1", "reasoning_effort": "high"},
        "claude": {"timeout": 1.5},
    }

    followed = client.get("/ajustes?ok=1")
    assert "Guardado. El próximo trabajo usará: motor <b>Claude" in followed.text


@pytest.mark.parametrize(
    "overrides",
    [
        {"codex.reasoning_effort": "ultra"},
        {"timeout": "-5"},
        {"timeout": "abc"},
        {"claude.timeout": "0"},
        {"antigravity.timeout": "nan"},
    ],
)
def test_post_error_rerenders_with_400_and_keeps_input(client, config_path, overrides):
    response = client.post("/ajustes", data=_form(**{"codex.model": "mi-modelo", **overrides}))

    assert response.status_code == 400
    assert 'class="callout callout-error"' in response.text
    assert 'value="mi-modelo"' in response.text
    assert not config_path.exists()


LABELS = {
    "enabled": True,
    "max_tags": 6,
    "categories": ["Ciencia", 'Economía "y" empresa'],
    "aliases": {"ai": "ia", "c++": "cpp"},
}


def test_labels_roundtrip(config_path):
    data = {"harness": "claude", "labels": LABELS}
    assert tomllib.loads(dump_toml(data)) == data
    save_config(config_path, data)
    assert read_config(config_path) == data


def test_save_preserves_existing_labels(config_path):
    save_config(config_path, {"harness": "codex", "labels": LABELS})
    save_config(config_path, {"harness": "claude"})
    assert read_config(config_path) == {"harness": "claude", "labels": LABELS}


def test_form_post_keeps_labels(client, config_path):
    save_config(config_path, {"labels": LABELS})
    response = client.post("/ajustes", data=_form(harness="claude"), follow_redirects=False)
    assert response.status_code in (302, 303)
    assert read_config(config_path) == {"harness": "claude", "labels": LABELS}


def test_settings_hosts_library_relabel_above_engines(client):
    html = client.get("/ajustes").text
    section = html.split('class="card settings-library"', 1)[1].split("</section>", 1)[0]
    assert "Gestión de la biblioteca" in html
    assert "Etiquetar síntesis sin clasificar" in section
    assert 'action="/trabajos/reclasificar"' in section
    assert html.index('class="card settings-library"') < html.index('action="/ajustes"')


def test_library_confirm_states_count_engine_and_background_job(client):
    html = client.get("/ajustes").text
    assert "Se reclasificarán 0 síntesis con Codex" in html
    assert "editadas a mano se conservan" in html
    assert "trabajo en segundo plano" in html


def test_active_engine_card_comes_first_and_others_are_collapsed(client, config_path):
    config_path.write_text('harness = "claude"\n', encoding="utf-8")

    html = client.get("/ajustes").text

    assert html.index("card-active") < html.index('<details class="others"')
    details = html.split('<details class="others"', 1)[1]
    assert html.index("Motor activo") < html.index('<details class="others"')
    assert "Codex" in details and "Antigravity" in details
    assert "Claude" not in details.split("</details>", 1)[0]


def test_override_badge_only_on_overridden_fields(client, config_path, monkeypatch):
    config_path.write_text('harness = "claude"\n\n[codex]\nmodel = "gpt-file"\n', encoding="utf-8")
    monkeypatch.setenv("ALGRANO_CODEX_MODEL", "env-model")

    html = client.get("/ajustes").text

    assert html.count("badge-override") == 1
    assert "no se usa" in html


def test_dotenv_override_uses_dotenv_badge(client, config_path, tmp_path):
    config_path.write_text('[codex]\nmodel = "gpt-file"\n', encoding="utf-8")
    (tmp_path / ".env").write_text("ALGRANO_CODEX_MODEL=dot-model\n", encoding="utf-8")

    html = client.get("/ajustes").text

    assert "Controlado por .env" in html
    assert "ALGRANO_CODEX_MODEL" in html


def test_save_warning_names_file_and_backup(client, config_path):
    html = client.get("/ajustes").text
    note = html.split('class="field-hint save-note"', 1)[1].split("</p>", 1)[0]
    assert "se pierden los comentarios" in note
    assert ">algrano.toml<" in note
    assert str(config_path.with_name("algrano.toml.bak")) in note


def test_success_warns_when_saved_value_is_overridden_by_env(client, monkeypatch):
    monkeypatch.setenv("ALGRANO_CODEX_MODEL", "env-model")
    client.post("/ajustes", data=_form(**{"codex.model": "m1"}), follow_redirects=False)

    html = client.get("/ajustes?ok=1").text

    assert "ALGRANO_CODEX_MODEL" in html
    assert "sobrescribe un valor guardado" in html


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"codex.reasoning_effort": "ultra"}, "codex-reasoning_effort"),
        ({"timeout": "-5"}, "timeout"),
        ({"claude.timeout": "0"}, "claude-timeout"),
    ],
)
def test_validation_error_is_next_to_field(client, overrides, field):
    response = client.post("/ajustes", data=_form(**overrides))

    assert response.status_code == 400
    assert f'aria-describedby="err-{field}"' in response.text
    assert f'id="err-{field}"' in response.text
    assert 'aria-invalid="true"' in response.text
    assert "No se guardó. Corrige los campos marcados." in response.text
