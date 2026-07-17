"""P2-8 对话长期摘要记忆测试（LLM 调用用 monkeypatch 模拟）。"""
from unittest.mock import AsyncMock, Mock

import pytest

import app.core.memory.conversation_summary as cs
from app.config.settings import settings


def _fake_acompletion(content: str):
    class Msg:
        choices = [type("C", (), {"message": type("M", (), {"content": content})()})()]

    async def _fake(*args, **kwargs):
        return Msg()

    return _fake


async def test_build_summary_merges(monkeypatch):
    import litellm

    monkeypatch.setattr(litellm, "acompletion", _fake_acompletion("合并后的摘要"))
    out = await cs.build_summary("旧摘要", "用户：你好\n助手：你好", "openai/qwen-turbo")
    assert out == "合并后的摘要"


async def test_build_summary_fallback_on_error(monkeypatch):
    import litellm

    async def boom(*args, **kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr(litellm, "acompletion", boom)
    out = await cs.build_summary("旧摘要", "新对话", "m")
    assert out == "旧摘要"  # 异常时沿用旧摘要


async def test_update_summary_no_conversation(monkeypatch):
    """对话不存在时安全返回空串，不抛错。"""
    fake_db = AsyncMock()
    fake_db.execute.return_value = AsyncMock(scalar_one_or_none=lambda: None)
    out = await cs.update_conversation_summary(fake_db, "cid", "m")
    assert out == ""


async def test_update_summary_writes(monkeypatch):
    """对话存在时合并摘要并写回（用 fake LLM）。"""
    import litellm

    monkeypatch.setattr(litellm, "acompletion", _fake_acompletion("新摘要"))

    conv = type("Conv", (), {"summary": ""})()
    fake_db = AsyncMock()
    # execute 返回可控结果：取对话 -> conv；取历史消息 -> 一条用户消息（非空，触发 LLM 合并）
    msg = type("M", (), {"role": "user", "content": "你好"})()
    result = Mock()
    result.scalar_one_or_none.return_value = conv
    result.scalars.return_value.all.return_value = [msg]
    fake_db.execute.return_value = result

    out = await cs.update_conversation_summary(fake_db, "cid", "m")
    assert out == "新摘要"
    assert conv.summary == "新摘要"
    fake_db.commit.assert_awaited()


async def test_maybe_update_summary_threshold(monkeypatch):
    """未达轮数阈值时不触发 LLM。"""
    called = {"n": 0}

    async def _fake_update(db, cid, model=None):
        called["n"] += 1
        return ""

    monkeypatch.setattr(cs, "update_conversation_summary", _fake_update)
    fake_db = AsyncMock()
    # 用户轮数由 execute 返回值决定
    result = Mock()
    result.scalar.return_value = 2
    fake_db.execute.return_value = result

    await cs.maybe_update_summary(fake_db, "cid", "m")
    assert called["n"] == 0

    # 轮数为 4 -> 触发更新
    result.scalar.return_value = 4
    await cs.maybe_update_summary(fake_db, "cid", "m")
    assert called["n"] == 1
