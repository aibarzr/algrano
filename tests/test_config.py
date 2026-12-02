from __future__ import annotations

import pytest

from algrano.config import HarnessSettings, LabelSettings, Settings, load_settings
from algrano.models import ConfigError


def load(tmp_path, env=None, toml=None, dotenv=None, config_path=None):
    if toml is not None:
        (tmp_path / "algrano.toml").write_text(toml, encoding="utf-8")
    if dotenv is not None:
        (tmp_path / ".env").write_text(dotenv, encoding="utf-8")
    return load_settings(
        config_path,
        env=env or {},
        dotenv_path=tmp_path / ".env",
        default_config=tmp_path / "algrano.toml",
    )


def test_defaults(tmp_path):
    s = load(tmp_path)
    assert s.warnings == ()
    a = s.active()
    assert (a.harness, a.model, a.reasoning_effort, a.timeout, a.bin) == (
        "codex",
        None,
        None,
        600,
        "codex",
    )


def test_toml_only(tmp_path):
    toml = '[codex]\nmodel = "m"\nreasoning_effort = "low"\ntimeout = 30\nbin = "/x/codex"\n'
    a = load(tmp_path, toml=toml).active()
    assert (a.model, a.reasoning_effort, a.timeout, a.bin) == ("m", "low", 30, "/x/codex")


def test_toml_harness_and_tables(tmp_path):
    toml = (
        'harness = "claude"\ntimeout = 100\n[claude]\nmodel = "opus"\nreasoning_effort = "max"\n'
        '[codex]\nmodel = "g"\n'
    )
    s = load(tmp_path, toml=toml)
    a = s.active()
    assert (a.harness, a.model, a.reasoning_effort, a.timeout, a.bin) == (
        "claude",
        "opus",
        "max",
        100,
        "claude",
    )
    assert s.harnesses["codex"] == HarnessSettings(model="g")
    assert load(tmp_path, toml="[antigravity]\n", env={}).table("antigravity").bin is None
    assert s.override(harness="antigravity").active().bin == "agy"


def test_dotenv_over_toml(tmp_path):
    toml = '[codex]\nmodel = "a"\nreasoning_effort = "low"\n'
    a = load(tmp_path, toml=toml, dotenv="ALGRANO_CODEX_MODEL=b\n").active()
    assert (a.model, a.reasoning_effort) == ("b", "low")


def test_env_over_dotenv(tmp_path):
    s = load(
        tmp_path,
        env={"ALGRANO_CODEX_MODEL": "c", "ALGRANO_TIMEOUT": "12.5", "ALGRANO_HARNESS": "claude"},
        dotenv="ALGRANO_CODEX_MODEL=b\nALGRANO_TIMEOUT=99\nALGRANO_HARNESS=codex\n",
    )
    assert s.harness == "claude"
    assert s.timeout == 12.5
    assert s.table("codex").model == "c"


def test_per_harness_env(tmp_path):
    env = {
        "ALGRANO_CLAUDE_MODEL": "sonnet",
        "ALGRANO_CLAUDE_REASONING_EFFORT": "max",
        "ALGRANO_CLAUDE_TIMEOUT": "9",
        "ALGRANO_ANTIGRAVITY_BIN": "/o/agy",
        "ALGRANO_HARNESS": "claude",
    }
    s = load(tmp_path, env=env)
    a = s.active()
    assert (a.model, a.reasoning_effort, a.timeout) == ("sonnet", "max", 9)
    assert s.table("antigravity").bin == "/o/agy"


def test_empty_values_ignored(tmp_path):
    s = load(tmp_path, env={"ALGRANO_CODEX_MODEL": ""}, dotenv="ALGRANO_CODEX_MODEL=b\n")
    assert s.active().model == "b"


def test_dotenv_parsing(tmp_path):
    dotenv = (
        "# comentario\n\nexport ALGRANO_CODEX_MODEL='gpt x'\n"
        'ALGRANO_CODEX_REASONING_EFFORT="high"\nOTRA=cosa\nsin_igual\n'
    )
    a = load(tmp_path, dotenv=dotenv).active()
    assert (a.model, a.reasoning_effort) == ("gpt x", "high")


def test_legacy_aliases_map_to_codex_with_warning(tmp_path):
    s = load(tmp_path, env={"ALGRANO_MODEL": "m", "ALGRANO_REASONING_EFFORT": "low"})
    assert s.table("codex") == HarnessSettings(model="m", reasoning_effort="low")
    assert "aviso: ALGRANO_MODEL está obsoleta; usa ALGRANO_CODEX_MODEL." in s.warnings
    assert len(s.warnings) == 2


def test_legacy_alias_from_dotenv_and_specific_wins(tmp_path):
    s = load(tmp_path, dotenv="ALGRANO_MODEL=viejo\nALGRANO_CODEX_MODEL=nuevo\n")
    assert s.table("codex").model == "nuevo"
    assert any("ALGRANO_MODEL" in w for w in s.warnings)


def test_legacy_effort_validated_for_codex(tmp_path):
    with pytest.raises(ConfigError, match="ALGRANO_REASONING_EFFORT"):
        load(tmp_path, env={"ALGRANO_REASONING_EFFORT": "minimal"})


def test_timeout_precedence(tmp_path):
    assert load(tmp_path, toml="timeout = 50\n").active().timeout == 50
    assert load(tmp_path, toml="timeout = 50\n[codex]\ntimeout = 600\n").active().timeout == 600
    s = load(tmp_path, toml="timeout = 50\n[codex]\ntimeout = 70\n")
    assert s.active().timeout == 70
    assert s.override(timeout=5).active().timeout == 5
    assert s.override(harness="claude").active().timeout == 50
    assert s.override(harness="claude", timeout=5).active().timeout == 5


def test_override_ignores_none():
    s = Settings().override(model="m", reasoning_effort="low", timeout=10)
    s2 = s.override(model=None, reasoning_effort="high", timeout=None)
    a = s2.active()
    assert (a.model, a.reasoning_effort, a.timeout) == ("m", "high", 10)


def test_override_harness_applies_flags_to_new_active():
    s = Settings().override(harness="claude", model="opus", reasoning_effort="max")
    a = s.active()
    assert (a.harness, a.model, a.reasoning_effort, a.bin) == ("claude", "opus", "max", "claude")
    assert s.table("codex") == HarnessSettings()


def test_override_invalid_effort_for_active_harness():
    with pytest.raises(ConfigError, match="claude no admite 'minimal'.*low, medium"):
        Settings().override(harness="claude", reasoning_effort="minimal")
    with pytest.raises(ConfigError, match="codex no admite 'minimal'"):
        Settings().override(reasoning_effort="minimal")
    assert Settings().override(reasoning_effort="max").active().reasoning_effort == "max"


def test_override_harness_keeps_tables_separate(tmp_path):
    s = load(tmp_path, toml='[codex]\nreasoning_effort = "high"\n')
    assert s.override(harness="claude", reasoning_effort="max").table("codex").reasoning_effort == (
        "high"
    )
    # El esfuerzo de otra tabla no afecta al harness activo.
    assert s.override(harness="claude").active().reasoning_effort is None


def test_override_unknown_harness():
    with pytest.raises(ConfigError, match="cursor"):
        Settings().override(harness="cursor")


def test_effort_validated_per_table(tmp_path):
    load(tmp_path, toml='[claude]\nreasoning_effort = "max"\n')
    with pytest.raises(ConfigError, match=r"claude no admite 'minimal'.*algrano\.toml"):
        load(tmp_path, toml='[claude]\nreasoning_effort = "minimal"\n')
    with pytest.raises(ConfigError, match="ALGRANO_ANTIGRAVITY_REASONING_EFFORT"):
        load(tmp_path, toml="", env={"ALGRANO_ANTIGRAVITY_REASONING_EFFORT": "minimal"})


def test_unknown_harness(tmp_path):
    with pytest.raises(ConfigError, match=r"cursor.*algrano\.toml"):
        load(tmp_path, toml='harness = "cursor"\n')
    with pytest.raises(ConfigError, match="ALGRANO_HARNESS"):
        load(tmp_path, env={"ALGRANO_HARNESS": "cursor"})


def test_explicit_config(tmp_path):
    path = tmp_path / "otro.toml"
    path.write_text('[codex]\nmodel = "x"\n', encoding="utf-8")
    assert load(tmp_path, config_path=path).active().model == "x"


def test_explicit_missing_config(tmp_path):
    with pytest.raises(ConfigError, match="nada.toml"):
        load(tmp_path, config_path=tmp_path / "nada.toml")


@pytest.mark.parametrize(
    "toml",
    [
        "[codex]\nmodelo = 'x'\n",
        "[otra]\na = 1\n",
        "otra = 1\n",
        "[codex]\nreasoning_effort = 'bogus'\n",
        "[codex]\ntimeout = 0\n",
        "[claude]\ntimeout = -1\n",
        "timeout = 0\n",
        "timeout = 'x'\n",
        "harness = 3\n",
        "[codex]\ntimeout = true\n",
        "[codex]\nmodel = 3\n",
        "[claude]\nbin = 3\n",
        "codex = 1\n",
        "[codex\n",
    ],
)
def test_invalid_toml(tmp_path, toml):
    with pytest.raises(ConfigError):
        load(tmp_path, toml=toml)


def test_unknown_key_names_key_and_file(tmp_path):
    with pytest.raises(ConfigError, match=r"modelo.*algrano\.toml"):
        load(tmp_path, toml="[claude]\nmodelo = 'x'\n")


def test_non_numeric_timeout_env(tmp_path):
    with pytest.raises(ConfigError, match="ALGRANO_TIMEOUT"):
        load(tmp_path, env={"ALGRANO_TIMEOUT": "abc"})
    with pytest.raises(ConfigError, match="ALGRANO_CLAUDE_TIMEOUT"):
        load(tmp_path, env={"ALGRANO_CLAUDE_TIMEOUT": "abc"})


def test_labels_defaults(tmp_path):
    s = load(tmp_path)
    assert s.labels == LabelSettings()
    assert s.labels.enabled and s.labels.max_tags == 8


def test_labels_table(tmp_path):
    toml = (
        '[labels]\nenabled = false\nmax_tags = 5\ncategories = ["Ciencia", "Economía"]\n'
        '[labels.aliases]\nai = "ia"\n'
    )
    s = load(tmp_path, toml=toml)
    assert s.labels == LabelSettings(False, 5, ("Ciencia", "Economía"), {"ai": "ia"})
    assert s.override(model="m").labels == s.labels


@pytest.mark.parametrize(
    "toml",
    [
        "[labels]\nenabled = 1\n",
        "[labels]\nmax_tags = 0\n",
        "[labels]\nmax_tags = 21\n",
        "[labels]\nmax_tags = true\n",
        "[labels]\ncategories = [1]\n",
        '[labels]\ncategories = "x"\n',
        "[labels.aliases]\na = 1\n",
        "[labels]\nfoo = 1\n",
        "labels = 3\n",
    ],
)
def test_labels_invalid(tmp_path, toml):
    with pytest.raises(ConfigError):
        load(tmp_path, toml=toml)


def test_labels_enabled_env(tmp_path):
    assert load(tmp_path, env={"ALGRANO_LABELS_ENABLED": "0"}).labels.enabled is False
    toml = "[labels]\nenabled = false\n"
    assert load(tmp_path, env={"ALGRANO_LABELS_ENABLED": "true"}, toml=toml).labels.enabled
    with pytest.raises(ConfigError):
        load(tmp_path, env={"ALGRANO_LABELS_ENABLED": "quizá"})
