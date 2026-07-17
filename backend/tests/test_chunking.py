"""P0-2 分块策略纯函数测试（无外部依赖）。"""
import app.core.rag.chunking as ch


def test_recursive_splits_long_text():
    text = "甲" * 600
    chunks = ch.split_text_recursive(text, chunk_size=100, chunk_overlap=20)
    assert len(chunks) >= 2
    # 块尺寸不超过 chunk_size 太多（含 overlap 允许略超）
    assert all(len(c) <= 120 for c in chunks)


def test_recursive_short_text_single():
    assert ch.split_text_recursive("短文本", 100, 20) == ["短文本"]


def test_parent_child_containment():
    text = "乙" * 2000
    parents = ch.split_parent_child(text, parent_size=200, child_size=50, child_overlap=10)
    assert parents
    for parent_text, children in parents:
        for child in children:
            assert child in parent_text  # child 必为 parent 子串


def test_semantic_with_fake_embed():
    def fake_embed(texts):
        # 相邻句相似度极低 -> 每句独立成块
        return [[0.0, 1.0] for _ in texts]

    text = "句子一。句子二。句子三。"
    out = ch.split_text_semantic(
        text, chunk_size=100, chunk_overlap=20, separators=None,
        embed_fn=fake_embed, breakpoint_threshold=0.3,
    )
    assert len(out) >= 1


def test_semantic_fallback_when_embed_fails():
    def boom(texts):
        raise RuntimeError("embed down")

    text = "句子一。句子二。句子三。"
    out = ch.split_text_semantic(
        text, chunk_size=100, chunk_overlap=20, separators=None,
        embed_fn=boom, breakpoint_threshold=0.3,
    )
    # 回退到 recursive，仍产出非空结果
    assert out
