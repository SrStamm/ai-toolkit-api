"""Tests for RAG prompt instructions."""

from app.api.retrieval_engine.prompt import PROMPT_RAG_JSON, PROMPT_RAG_STREAM

CITATION_INSTRUCTION = (
    "Cite the context blocks you use by including their [n] markers "
    'in the answer text (for example, "See [1].")'
)


def test_json_prompt_instructs_citation_markers() -> None:
    assert CITATION_INSTRUCTION in PROMPT_RAG_JSON
    assert '{{"answer": "your answer here"}}' in PROMPT_RAG_JSON


def test_stream_prompt_instructs_citation_markers() -> None:
    assert CITATION_INSTRUCTION in PROMPT_RAG_STREAM
    assert "without any JSON formatting" in PROMPT_RAG_STREAM
