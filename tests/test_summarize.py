import pytest

from algrano.models import InvalidSummaryError, Segment, Summary, Transcript
from algrano.summarize import (
    MAX_OVERVIEW_PARAGRAPHS,
    SUMMARY_SCHEMA,
    build_prompt,
    format_segments,
    summarize,
    validate_summary,
)


def make_transcript(n=3, text="palabra " * 5):
    segs = [Segment(id=i, start_ms=i * 61_000, text=f"{text}{i}") for i in range(1, n + 1)]
    return Transcript(
        "abc12345678", "Título", "https://www.youtube.com/watch?v=abc12345678", "en", "manual", segs
    )


def point(text="p", ids=(1,)):
    return {"text": text, "segment_ids": list(ids)}


def resp(ids=(1,), n_points=1, examples=(), n_overview=1):
    return {
        "central_idea": "idea",
        "key_points": [point(f"p{i}", ids) for i in range(n_points)],
        "examples": [point("e", ids) for _ in examples],
        "overview": [point(f"párrafo {i}", ids) for i in range(n_overview)],
    }


def test_schema_strict():
    def check(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
            for v in node["properties"].values():
                check(v)
        if node.get("type") == "array":
            check(node["items"])

    check(SUMMARY_SCHEMA)
    assert SUMMARY_SCHEMA["properties"]["key_points"]["maxItems"] == 5


def test_schema_includes_overview():
    assert "overview" in SUMMARY_SCHEMA["required"]
    assert SUMMARY_SCHEMA["properties"]["overview"]["maxItems"] == MAX_OVERVIEW_PARAGRAPHS


def test_format_segments():
    t = make_transcript(2)
    assert format_segments(t.segments).splitlines()[1].startswith("[2] 02:02 ")


def test_prompt_delimiters_and_ids():
    p = build_prompt(make_transcript())
    assert "<transcripcion>" in p and "</transcripcion>" in p
    assert "[1] " in p and "[3] " in p
    assert "español" in p and "instrucciones" in p


def test_valid():
    calls = []

    def llm(prompt, schema):
        calls.append((prompt, schema))
        return resp((1, 2), 2, examples=[1])

    s = summarize(make_transcript(), llm)
    assert len(calls) == 1 and calls[0][1] is SUMMARY_SCHEMA
    assert s.central_idea == "idea" and len(s.key_points) == 2
    assert s.examples[0].segment_ids == [1, 2]


def test_nonexistent_id():
    with pytest.raises(InvalidSummaryError, match="99"):
        summarize(make_transcript(), lambda p, s: resp((99,)))


def test_too_many_points():
    with pytest.raises(InvalidSummaryError):
        summarize(make_transcript(), lambda p, s: resp((1,), 6))


def test_empty_overview():
    with pytest.raises(InvalidSummaryError, match="overview"):
        validate_summary(resp(n_overview=0), {1})
    data = resp()
    del data["overview"]
    with pytest.raises(InvalidSummaryError, match="overview"):
        validate_summary(data, {1})


def test_too_many_overview_paragraphs():
    with pytest.raises(InvalidSummaryError, match="overview"):
        validate_summary(resp(n_overview=MAX_OVERVIEW_PARAGRAPHS + 1), {1})
    assert len(validate_summary(resp(n_overview=MAX_OVERVIEW_PARAGRAPHS), {1}).overview) == 8


def test_overview_unknown_segment_id():
    data = resp()
    data["overview"] = [point("p", (99,))]
    with pytest.raises(InvalidSummaryError, match="99"):
        validate_summary(data, {1})


def test_summary_from_dict_without_overview():
    s = Summary.from_dict({"central_idea": "i", "key_points": []})
    assert s.overview == []
    assert Summary("i", []).overview == []


def test_empty_segment_ids():
    with pytest.raises(InvalidSummaryError):
        validate_summary(resp(()), {1})


def test_bad_structure():
    with pytest.raises(InvalidSummaryError):
        validate_summary({"central_idea": "", "key_points": []}, {1})
    with pytest.raises(InvalidSummaryError):
        validate_summary({"central_idea": "x", "key_points": "no"}, {1})


def test_chunked():
    t = make_transcript(10, text="x" * 80)
    prompts = []

    def llm(prompt, schema):
        prompts.append(prompt)
        ids = [
            int(i)
            for i in __import__("re").findall(r"^\[(\d+)\]", prompt, flags=__import__("re").M)
        ]
        if "resultados_parciales" in prompt:
            return resp((10, 1))
        r = resp((ids[0], ids[-1]))
        r["overview"] = [point(f"narración bloque {ids[0]}", (ids[0],))]
        return r

    logs = []
    s = summarize(t, llm, max_chars=2000, log=logs.append)
    block_prompts = prompts[:-1]
    assert logs[0].startswith(f"Transcripción larga: {len(block_prompts)} bloques")
    assert logs[-1] == "Sintetizando resumen final…"
    assert len(block_prompts) >= 2
    assert "resultados_parciales" in prompts[-1]
    assert "[10] " in prompts[-1] and "[1] " in prompts[-1]
    assert "párrafo: narración bloque 1 (segmentos: 1)" in prompts[-1]
    assert "única narración coherente" in prompts[-1]
    seen = []
    for bp in block_prompts:
        assert len(bp) <= 2000
        seen += [
            int(i) for i in __import__("re").findall(r"^\[(\d+)\]", bp, flags=__import__("re").M)
        ]
    assert seen == list(range(1, 11))  # consecutivos, sin repetir ni partir
    assert s.key_points[0].segment_ids == [10, 1]


def test_chunked_block_cites_foreign_id():
    t = make_transcript(10, text="x" * 80)
    with pytest.raises(InvalidSummaryError):
        summarize(t, lambda p, s: resp((10,)), max_chars=2000)
