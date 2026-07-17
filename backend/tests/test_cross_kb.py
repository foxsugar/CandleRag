"""P2-7 跨知识库全局检索测试（用 fake retriever / reranker，无外部依赖）。"""
import pytest

import app.core.rag.pipeline as P
from app.config.settings import settings


class _FakeReranker:
    def rerank(self, query, docs, top_k):
        return docs[:top_k]


class _FakeRetriever:
    def hybrid_search(self, collection_name, query, k, filter=None):
        return [
            {
                "id": f"{collection_name}-{i}",
                "document": f"doc {i} from {collection_name}",
                "metadata": {"kb": collection_name},
            }
            for i in range(3)
        ]


def _make_pipeline(monkeypatch):
    monkeypatch.setattr(P, "get_reranker", lambda: _FakeReranker())
    retr = _FakeRetriever()
    return P.RAGPipeline(
        retriever=retr, vector_store=None, use_reranker=True, use_hybrid=True
    )


async def test_retrieve_multi_merges_and_tags(monkeypatch):
    pipe = _make_pipeline(monkeypatch)
    docs = await pipe.retrieve_multi(["kb_a", "kb_b"], "query", k=5)
    # 每库 3 篇 -> 合并 6，全局重排序 top_k=5 -> 5
    assert len(docs) == 5
    assert all("kb_collection" in d for d in docs)
    assert {d["kb_collection"] for d in docs} == {"kb_a", "kb_b"}


async def test_retrieve_multi_single_collection(monkeypatch):
    pipe = _make_pipeline(monkeypatch)
    docs = await pipe.retrieve_multi(["kb_a"], "query", k=5)
    # 单库直接走 retrieve，3 篇全部保留
    assert len(docs) == 3


async def test_retrieve_multi_empty(monkeypatch):
    pipe = _make_pipeline(monkeypatch)
    assert await pipe.retrieve_multi([], "query") == []


async def test_retrieve_multi_handles_failure(monkeypatch):
    class _SelectiveBrokenRetriever:
        def hybrid_search(self, collection_name, query, k, filter=None):
            if collection_name == "bad":
                raise RuntimeError("boom")
            return [
                {"id": f"{collection_name}-{i}", "document": f"doc {i}",
                 "metadata": {}}
                for i in range(3)
            ]

    monkeypatch.setattr(P, "get_reranker", lambda: _FakeReranker())
    pipe = P.RAGPipeline(
        retriever=_SelectiveBrokenRetriever(), vector_store=None, use_reranker=True, use_hybrid=True
    )
    # 一个库失败不影响另一个库
    docs = await pipe.retrieve_multi(["bad", "kb_b"], "query", k=5)
    assert len(docs) == 3
    assert all(d["kb_collection"] == "kb_b" for d in docs)
