"""P1-4 / P1-5 可靠性层测试（LLM 评分用 monkeypatch 模拟）。"""
import json

import app.core.rag.reliability as rel
from app.config.settings import settings


async def test_grade_no_docs_web(monkeypatch):
    monkeypatch.setattr(settings, "CORRECTIVE_ENABLED", True)
    monkeypatch.setattr(settings, "CORRECTIVE_USE_LLM_GRADE", False)
    g = await rel.grade_retrieval("问题", [], web_enabled=True)
    assert g["decision"] == "web"


async def test_grade_no_docs_refuse(monkeypatch):
    monkeypatch.setattr(settings, "CORRECTIVE_ENABLED", True)
    monkeypatch.setattr(settings, "CORRECTIVE_USE_LLM_GRADE", False)
    g = await rel.grade_retrieval("问题", [], web_enabled=False)
    assert g["decision"] == "refuse"


async def test_grade_low_score_to_web(monkeypatch):
    monkeypatch.setattr(settings, "CORRECTIVE_ENABLED", True)
    monkeypatch.setattr(settings, "CORRECTIVE_USE_LLM_GRADE", False)
    monkeypatch.setattr(settings, "CORRECTIVE_MIN_RERANK_SCORE", 0.5)
    docs = [{"rerank_score": 0.1, "document": "x"}]
    g = await rel.grade_retrieval("问题", docs, web_enabled=True)
    assert g["decision"] == "web"


async def test_grade_high_score_proceed(monkeypatch):
    monkeypatch.setattr(settings, "CORRECTIVE_ENABLED", True)
    monkeypatch.setattr(settings, "CORRECTIVE_USE_LLM_GRADE", False)
    monkeypatch.setattr(settings, "CORRECTIVE_MIN_RERANK_SCORE", 0.5)
    docs = [{"rerank_score": 0.9, "document": "x"}]
    g = await rel.grade_retrieval("问题", docs, web_enabled=True)
    assert g["decision"] == "proceed"


def _fake_acompletion(content: str):
    class Msg:
        choices = [type("C", (), {"message": type("M", (), {"content": content})()})()]

    async def _fake(*args, **kwargs):
        return Msg()

    return _fake


async def test_faithfulness_faithful(monkeypatch):
    import litellm

    payload = json.dumps({"faithful": True, "score": 0.9, "reason": "基于上下文"})
    monkeypatch.setattr(litellm, "acompletion", _fake_acompletion(payload))
    out = await rel.check_faithfulness("问题", "回答", "上下文")
    assert out["faithful"] is True
    assert out["score"] == 0.9


async def test_faithfulness_unfaithful(monkeypatch):
    import litellm

    payload = json.dumps({"faithful": False, "score": 0.2, "reason": "编造"})
    monkeypatch.setattr(litellm, "acompletion", _fake_acompletion(payload))
    out = await rel.check_faithfulness("问题", "回答", "上下文")
    assert out["faithful"] is False


async def test_faithfulness_no_context_passes(monkeypatch):
    out = await rel.check_faithfulness("问题", "回答", "")
    assert out["faithful"] is True
