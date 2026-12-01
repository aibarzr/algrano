from __future__ import annotations

import pytest

from algrano.config import Settings, load_settings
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
    assert load(tmp_path) == Settings(None, None, 600)


def test_toml_only(tmp_path):
    toml = '[codex]\nmodel = "m"\nreasoning_effort = "low"\ntimeout = 30\n'
    assert load(tmp_path, toml=toml) == Settings("m", "low", 30)


def test_dotenv_over_toml(tmp_path):
    toml = '[codex]\nmodel = "a"\nreasoning_effort = "low"\n'
    s = load(tmp_path, toml=toml, dotenv="ALGRANO_MODEL=b\n")
    assert (s.model, s.reasoning_effort) == ("b", "low")


def test_env_over_dotenv(tmp_path):
    s = load(
        tmp_path,
        env={"ALGRANO_MODEL": "c", "ALGRANO_TIMEOUT": "12.5"},
        dotenv="ALGRANO_MODEL=b\nALGRANO_TIMEOUT=99\n",
    )
    assert (s.model, s.timeout) == ("c", 12.5)


def test_empty_values_ignored(tmp_path):
    s = load(tmp_path, env={"ALGRANO_MODEL": ""}, dotenv="ALGRANO_MODEL=b\n")
    assert s.model == "b"


def test_dotenv_parsing(tmp_path):
    dotenv = (
        "# comentario\n\nexport ALGRANO_MODEL='gpt x'\n"
        'ALGRANO_REASONING_EFFORT="high"\nOTRA=cosa\nsin_igual\n'
    )
    s = load(tmp_path, dotenv=dotenv)
    assert (s.model, s.reasoning_effort) == ("gpt x", "high")


def test_override_ignores_none():
    s = Settings("m", "low", 10).override(model=None, reasoning_effort="high", timeout=None)
    assert s == Settings("m", "high", 10)


def test_explicit_config(tmp_path):
    path = tmp_path / "otro.toml"
    path.write_text('[codex]\nmodel = "x"\n', encoding="utf-8")
    assert load(tmp_path, config_path=path).model == "x"


def test_explicit_missing_config(tmp_path):
    with pytest.raises(ConfigError, match="nada.toml"):
        load(tmp_path, config_path=tmp_path / "nada.toml")


@pytest.mark.parametrize(
    "toml",
    [
        "[codex]\nmodelo = 'x'\n",
        "[otra]\na = 1\n",
        "[codex]\nreasoning_effort = 'bogus'\n",
        "[codex]\ntimeout = 0\n",
        "[codex]\ntimeout = true\n",
        "[codex]\nmodel = 3\n",
        "[codex\n",
    ],
)
def test_invalid_toml(tmp_path, toml):
    with pytest.raises(ConfigError):
        load(tmp_path, toml=toml)


def test_unknown_key_names_key_and_file(tmp_path):
    with pytest.raises(ConfigError, match=r"modelo.*algrano\.toml"):
        load(tmp_path, toml="[codex]\nmodelo = 'x'\n")


def test_non_numeric_timeout_env(tmp_path):
    with pytest.raises(ConfigError, match="ALGRANO_TIMEOUT"):
        load(tmp_path, env={"ALGRANO_TIMEOUT": "abc"})


def test_invalid_effort_env(tmp_path):
    with pytest.raises(ConfigError, match="ALGRANO_REASONING_EFFORT"):
        load(tmp_path, env={"ALGRANO_REASONING_EFFORT": "bogus"})
