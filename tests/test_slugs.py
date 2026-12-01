import pytest

from algrano.slugs import assign_slug, slugify


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Vídeo guay de IA", "video-guay-de-ia"),
        ("Mi Canal", "mi-canal"),
        ("¿Qué es RAG? | Parte 2", "que-es-rag-parte-2"),
        ("Año nuevo", "ano-nuevo"),
        ("Rock & Roll / Jazz: final", "rock-roll-jazz-final"),
        ("a---b   c", "a-b-c"),
        ("  --hola--  ", "hola"),
        ("Canal 2024", "canal-2024"),
    ],
)
def test_slugify_normalizes(text, expected):
    assert slugify(text, "fallback") == expected


@pytest.mark.parametrize("text", ["🔥🔥", "", "¿¡?!", "   ", "---"])
def test_slugify_empty_result_uses_fallback(text):
    assert slugify(text, "canal") == "canal"


def test_slugify_fallback_not_used_when_text_has_letters():
    assert slugify("🔥 hola", "canal") == "hola"


def test_slugify_truncates_at_last_hyphen_before_limit():
    # 20 palabras de 7 letras: el 80 cae en medio de la palabra 11 (su guion está en 79).
    text = "palabra " * 20
    result = slugify(text, "fallback")
    assert result == "-".join(["palabra"] * 10)  # 79 caracteres
    assert len(result) <= 80
    assert not result.endswith("-")


def test_slugify_hard_cuts_when_no_hyphen_in_range():
    text = "a" * 100
    assert slugify(text, "fallback") == "a" * 80


def test_slugify_strips_trailing_hyphen_after_cut():
    # El guion cae justo en la posición 80: el corte no debe dejar guion final.
    text = "a" * 79 + " b" + "c" * 10
    result = slugify(text, "fallback")
    assert result == "a" * 79
    assert len(result) == 79


@pytest.mark.parametrize(
    ("base", "taken", "expected"),
    [
        ("mi-canal", [], "mi-canal"),
        ("mi-canal", ["otro"], "mi-canal"),
        ("mi-canal", ["mi-canal"], "mi-canal-2"),
        ("mi-canal", ["mi-canal", "mi-canal-2"], "mi-canal-3"),
        ("mi-canal", ("mi-canal", "mi-canal-3"), "mi-canal-2"),
        ("mi-canal", iter(["mi-canal"]), "mi-canal-2"),
        ("mi-canal", {"mi-canal-2"}, "mi-canal"),
    ],
)
def test_assign_slug(base, taken, expected):
    assert assign_slug(base, taken) == expected
