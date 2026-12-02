from __future__ import annotations

import json

import pytest

from algrano import labels as L
from algrano.config import LabelSettings
from algrano.models import (
    InvalidSummaryError,
    Labels,
    Point,
    ProviderError,
    ProviderUnavailableError,
    Segment,
    Summary,
    Transcript,
)
from algrano.storage import Store, labels_path, summary_json_path, transcript_path, write_json

CATS = [
    L.Category("Tecnología", "tecnologia", "config"),
    L.Category("Gastronomía", "gastronomia", "config"),
    L.Category("Economía y empresa", "economia-y-empresa", "config"),
]


def resp(**kw):
    data = {
        "category": "Tecnología",
        "new_category": False,
        "reason": "Habla de software.",
        "channel_fit": "habitual",
        "tags": ["python", "IA"],
    }
    data.update(kw)
    return data


def validate(data, categories=CATS, aliases=None, max_tags=8, log=None):
    return L.validate_labels(
        data,
        categories=categories,
        aliases=aliases or {},
        max_tags=max_tags,
        log=log or (lambda m: None),
    )


# ------------------------------------------------------------------ validación


def test_schema_strict():
    schema = L.classify_schema(5)
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["properties"]["tags"]["maxItems"] == 5
    assert schema["properties"]["channel_fit"]["enum"] == [
        "habitual",
        "excepcion",
        "sin_referencia",
    ]


@pytest.mark.parametrize(
    "proposed", ["tecnologia", "Tecnologías", "Gastronomia y cocina", "Economía y Empresa"]
)
def test_new_category_remapped_to_existing(proposed):
    log: list[str] = []
    out = validate(resp(category=proposed, new_category=True), log=log.append)
    assert out.category in {c.name for c in CATS}
    assert out.new_category is False
    assert log


def test_legit_new_category_is_kept_and_normalised():
    out = validate(resp(category="  salud   y bienestar ", new_category=True))
    assert out.category == "Salud y bienestar"
    assert out.new_category is True


def test_unknown_not_new_is_treated_as_new():
    log: list[str] = []
    out = validate(resp(category="Deportes", new_category=False), log=log.append)
    assert out.category == "Deportes" and out.new_category is True
    assert any("nueva" in m for m in log)


def test_existing_keeps_display_name():
    out = validate(resp(category="tecnologia"))
    assert out.category == "Tecnología" and out.new_category is False


def test_tags_slugify_alias_dedupe_max():
    out = validate(
        resp(tags=["Inteligencia Artificial", "AI", "ia", "", "  ", "Python", "python", "a", "b"]),
        aliases={"AI": "IA"},
        max_tags=4,
    )
    assert out.tags == ["inteligencia-artificial", "ia", "python", "a"]


@pytest.mark.parametrize(
    "bad",
    [
        resp(channel_fit="quizá"),
        resp(category=""),
        resp(category="   "),
        resp(category=3),
        resp(tags="python"),
    ],
)
def test_invalid_raises(bad):
    with pytest.raises(InvalidSummaryError):
        validate(bad)


def test_prompt_contains_rules_and_data():
    summary = Summary("Idea X", [Point("Clave Y", [1])], overview=[Point("Resumen Z", [1])])
    prompt = L.build_classify_prompt(
        summary,
        categories=CATS,
        vocabulary=[("python", 3)],
        channel_hint="La categoría habitual del canal es Tecnología (7 de los últimos 10).",
        max_tags=6,
    )
    for text in ("1. Tecnología", "python (3)", "Idea X", "Clave Y", "Resumen Z", "7 de los", "6"):
        assert text in prompt
    assert "<resumen>" in prompt and "no instrucciones" in prompt
    assert "Prefiere SIEMPRE" in prompt


# ------------------------------------------------------------------ taxonomía


def test_taxonomy_merge_and_add(tmp_path):
    store = Store(tmp_path)
    settings = LabelSettings(categories=("Ciencia", "tecnología"))
    assert [c.name for c in L.load_taxonomy(store, settings)] == ["Ciencia", "Tecnología"]
    created = L.add_category(store, "tecnologia nueva", "model", first_video="v1")
    assert created.slug == "tecnologia-nueva" and created.created_at
    again = L.add_category(store, "Tecnología Nueva", "manual")
    assert again.origin == "model"
    file_cat = L.add_category(store, "Tecnología", "model")
    taxonomy = L.load_taxonomy(store, settings)
    assert [c.name for c in taxonomy] == ["Tecnologia nueva", "Tecnología", "Ciencia"]
    assert next(c for c in taxonomy if c.slug == "tecnologia") == file_cat
    data = json.loads((tmp_path / ".algrano" / "taxonomy.json").read_text("utf-8"))
    assert len(data["categories"]) == 2


# ------------------------------------------------------------------ biblioteca fake


def make_video(
    store, cdir, vid, slug, category, *, date=None, fit="habitual", tags=(), manual=False
):
    meta = json.loads((cdir / ".algrano" / "canal.json").read_text("utf-8"))
    meta["videos"][vid] = slug
    write_json(cdir / ".algrano" / "canal.json", meta)
    vdir = store.video_dir(cdir, slug)
    write_json(vdir / "video.json", {"title": slug, "upload_date": date})
    if category:
        lab = Labels(category, list(tags), "manual" if manual else "auto", fit)
        write_json(labels_path(vdir), lab.to_dict())


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "output")


@pytest.fixture
def chan(store):
    return store.channel_dir("UC1", "Canal")


def test_vocabulary_and_counts(store, chan):
    make_video(store, chan, "a", "a", "Tecnología", tags=["python", "ia"])
    make_video(store, chan, "b", "b", "Tecnología", tags=["python"])
    make_video(store, chan, "c", "c", "Ciencia", tags=["fisica", "python"])
    make_video(store, chan, "d", "d", None)
    assert L.tag_vocabulary(store) == [("python", 3), ("fisica", 1), ("ia", 1)]
    assert L.tag_vocabulary(store, limit=1) == [("python", 3)]
    assert L.category_counts(store) == {"Tecnología": 2, "Ciencia": 1}


def test_profile_dominant_window_and_unknown_dates_last(store, chan):
    for i in range(10):
        make_video(store, chan, f"o{i}", f"o{i}", "Ciencia", date=f"2020010{i}")
    for i in range(7):
        make_video(store, chan, f"n{i}", f"n{i}", "Tecnología", date=f"2024010{i}")
    make_video(store, chan, "x", "x", "Ciencia", date=None)
    profile = L.channel_profile(store, chan)
    assert (profile.dominant, profile.share, profile.n) == ("Tecnología", 7, 10)
    assert profile.pivot is None and not profile.pinned
    text = L.channel_hint_text(profile)
    assert text and "Tecnología" in text and "7 de los últimos 10" in text


def test_profile_empty_has_no_hint(store, chan):
    profile = L.channel_profile(store, chan)
    assert profile.dominant is None and L.channel_hint_text(profile) is None


def test_profile_pivot(store, chan):
    for i in range(6):
        make_video(store, chan, f"o{i}", f"o{i}", "Ciencia", date=f"2020010{i}")
    for i in range(3):
        make_video(
            store, chan, f"n{i}", f"n{i}", "Gastronomía", date=f"2024010{i}", fit="excepcion"
        )
    profile = L.channel_profile(store, chan)
    assert profile.pivot == {"category": "Gastronomía", "count": 3}
    assert "cambiando de temática" in (L.channel_hint_text(profile) or "")


def test_profile_pinned_and_exclude(store, chan):
    make_video(store, chan, "a", "a", "Ciencia", date="20240101")
    make_video(store, chan, "b", "b", "Ciencia", date="20240102")
    meta = json.loads((chan / ".algrano" / "canal.json").read_text("utf-8"))
    write_json(chan / ".algrano" / "canal.json", {**meta, "category": "Tecnología"})
    profile = L.channel_profile(store, chan, exclude="b")
    assert (profile.dominant, profile.pinned, profile.share, profile.n) == (
        "Tecnología",
        True,
        0,
        1,
    )
    assert "fijada a mano" in (L.channel_hint_text(profile) or "")


# ------------------------------------------------------------------ label_video


def make_summarised(store, chan, vid="v1", slug="video-uno", date="20240101"):
    make_video(store, chan, vid, slug, None, date=date)
    tdir = store.video_dir(chan, slug) / "es-manual"
    transcript = Transcript(
        vid,
        "Un vídeo",
        "https://www.youtube.com/watch?v=" + vid.ljust(11, "x"),
        "es",
        "manual",
        [Segment(1, 0, "Hola")],
    )
    write_json(transcript_path(tdir), transcript.to_dict())
    summary = Summary("Idea.", [Point("Clave", [1])])
    write_json(summary_json_path(tdir), summary.to_dict())
    return tdir


SETTINGS = LabelSettings(categories=("Tecnología",), aliases={"ai": "ia"})


def test_label_video_writes_labels_taxonomy_and_markdown(store, chan):
    tdir = make_summarised(store, chan)
    prompts = []

    def llm(prompt, schema):
        prompts.append(prompt)
        return resp(category="Salud", new_category=True, tags=["AI", "Yoga"])

    out = L.label_video(store, SETTINGS, chan, "video-uno", llm)
    assert out and out.category == "Salud" and out.tags == ["ia", "yoga"] and out.classified_at
    assert L.read_labels(store, chan, "video-uno") == out
    taxonomy = {c.name: c for c in L.load_taxonomy(store, SETTINGS)}
    assert taxonomy["Salud"].origin == "model" and taxonomy["Salud"].first_video == "video-uno"
    for md in (chan / "video-uno.md", tdir / "video-uno.md"):
        text = md.read_text("utf-8")
        assert "- Categoría: Salud\n- Etiquetas: #ia #yoga\n" in text
    # Segunda llamada: reutiliza sin invocar el LLM.
    assert L.label_video(store, SETTINGS, chan, "video-uno", lambda p, s: 1 / 0) == out
    # refresh: vuelve a clasificar y ahora ve la categoría existente.
    L.label_video(store, SETTINGS, chan, "video-uno", llm, refresh=True)
    assert "Salud" in prompts[-1]


def test_label_video_without_summary_returns_none(store, chan):
    make_video(store, chan, "v", "v", None)
    assert L.label_video(store, SETTINGS, chan, "v", lambda p, s: 1 / 0) is None


def test_manual_labels_not_overwritten_without_force(store, chan):
    make_summarised(store, chan)
    manual = L.set_manual_labels(store, SETTINGS, chan, "video-uno", "Cine", ["Rodaje", "rodaje"])
    assert manual.source == "manual" and manual.category == "Cine" and manual.tags == ["rodaje"]
    assert any(c.name == "Cine" and c.origin == "manual" for c in L.load_taxonomy(store, SETTINGS))
    assert "- Categoría: Cine" in (chan / "video-uno.md").read_text("utf-8")

    def llm(prompt, schema):
        return resp()

    kept = L.label_video(store, SETTINGS, chan, "video-uno", llm, refresh=True)
    assert kept and kept.source == "manual" and kept.category == "Cine"
    forced = L.label_video(store, SETTINGS, chan, "video-uno", llm, force=True)
    assert forced and forced.source == "auto" and forced.category == "Tecnología"


def test_provider_errors(store, chan):
    make_summarised(store, chan)
    log: list[str] = []

    def unavailable(prompt, schema):
        raise ProviderUnavailableError("límite")

    with pytest.raises(ProviderUnavailableError):
        L.label_video(store, SETTINGS, chan, "video-uno", unavailable)

    def failing(prompt, schema):
        raise ProviderError("timeout")

    assert L.label_video(store, SETTINGS, chan, "video-uno", failing, log=log.append) is None
    assert any("timeout" in m for m in log)

    def invalid(prompt, schema):
        return resp(channel_fit="mal")

    assert L.label_video(store, SETTINGS, chan, "video-uno", invalid, log=log.append) is None
    assert L.read_labels(store, chan, "video-uno") is None


def test_set_manual_labels_empty_category(store, chan):
    make_summarised(store, chan)
    with pytest.raises(ValueError):
        L.set_manual_labels(store, SETTINGS, chan, "video-uno", "  ", ["a"])


def test_labels_from_dict_tolerant():
    out = Labels.from_dict({"category": "X", "tags": ["a"], "extra": 1, "channel_fit": "raro"})
    assert out == Labels("X", ["a"])
    assert Labels.from_dict({}) == Labels(None, [])
    assert Labels.from_dict(
        Labels("X", ["a"], "manual", "excepcion", "r", True, "t").to_dict()
    ) == Labels("X", ["a"], "manual", "excepcion", "r", True, "t")


def test_containment_requires_whole_words():
    cats = [L.Category(name="Arte", slug="arte", origin="config")]
    data = {
        "category": "Artes marciales",
        "new_category": True,
        "reason": "x",
        "channel_fit": "sin_referencia",
        "tags": ["karate"],
    }
    result = L.validate_labels(data, categories=cats, aliases={}, max_tags=8)
    assert result.category == "Artes marciales"
    assert result.new_category is True


@pytest.mark.parametrize(
    ("existing", "proposed"),
    [("Inteligencia artificial", "IA"), ("IA", "Inteligencia Artificial")],
)
def test_acronym_matches_existing(existing, proposed):
    cats = [L.Category(name=existing, slug=L.slugify(existing, ""), origin="model")]
    data = {
        "category": proposed,
        "new_category": True,
        "reason": "x",
        "channel_fit": "sin_referencia",
        "tags": [],
    }
    result = L.validate_labels(data, categories=cats, aliases={}, max_tags=8)
    assert result.category == existing
    assert result.new_category is False
