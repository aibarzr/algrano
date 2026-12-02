from __future__ import annotations

import pytest

from algrano import labels
from algrano.config import LabelSettings
from algrano.models import AlgranoError, Labels
from algrano.relabel import relabel
from algrano.storage import catalog_path, read_json
from tests.test_cli import _LabelLLM, _seed


def test_relabel_single_video(tmp_path):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    llm = _LabelLLM()
    result = relabel(store, LabelSettings(), llm, channel="canal", video="dos")
    assert llm.calls == 1
    assert result.counts["clasificados"] == 1
    assert labels.read_labels(store, cdir, "dos").category == "Ciencia"
    assert labels.read_labels(store, cdir, "uno") is None
    assert read_json(catalog_path(cdir))["videos"]["b" * 11]["category"] == "Ciencia"


def test_relabel_video_requires_channel_and_existence(tmp_path):
    store, _ = _seed(tmp_path, [("a" * 11, "uno", "20240101")])
    with pytest.raises(AlgranoError):
        relabel(store, LabelSettings(), _LabelLLM(), video="uno")
    with pytest.raises(AlgranoError):
        relabel(store, LabelSettings(), _LabelLLM(), channel="canal", video="nope")


def test_relabel_video_manual_needs_force(tmp_path):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101")])
    labels.write_labels(store, cdir, "uno", Labels("Cocina", ["pasta"], source="manual"))
    llm = _LabelLLM()
    kept = relabel(store, LabelSettings(), llm, channel="canal", video="uno")
    assert kept.counts["manuales"] == 1 and llm.calls == 0
    relabel(store, LabelSettings(), llm, channel="canal", video="uno", force=True)
    assert labels.read_labels(store, cdir, "uno").category == "Ciencia"


def test_relabel_interrupt_still_saves_catalog(tmp_path):
    store, cdir = _seed(tmp_path, [("a" * 11, "uno", "20240101"), ("b" * 11, "dos", "20240102")])
    seen = []

    def log(message):
        seen.append(message)
        if message == "dos":
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        relabel(store, LabelSettings(), _LabelLLM(), log=log)
    catalog = read_json(catalog_path(cdir))
    assert catalog["videos"]["a" * 11]["category"] == "Ciencia"
    assert (cdir / "_indice.md").exists()
