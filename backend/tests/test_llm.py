import asyncio

import pytest

from app import llm


def test_exhausted_model_is_skipped_without_waiting(monkeypatch):
    first, second, *_ = llm._models()
    monkeypatch.setattr(llm, "_resting", {first: llm.time.monotonic() + 9999})
    assert asyncio.run(llm._pick()) == second


def test_all_exhausted_fails_fast(monkeypatch):
    monkeypatch.setattr(llm, "_resting", {m: llm.time.monotonic() + 9999 for m in llm._models()})
    with pytest.raises(llm.LLMError):
        asyncio.run(llm._pick())
