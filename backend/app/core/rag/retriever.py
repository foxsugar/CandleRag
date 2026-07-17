"""Chroma 检索器封装（含混合检索：向量 + BM25 稀疏 + RRF/加权融合）"""
import logging
import re
from typing import List, Optional

from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.config.settings import settings

logger = logging.getLogger(__name__)


def _tokenize(text: str) -> List[str]:
    """中英文混合分词：中文用 jieba，英文/数字按词保留（小写）。

    仅保留「连续中文」或「连续字母数字」的词元，过滤标点/空白，
    使 BM25 既能命中中文片段也能命中英文术语、ID、代码。
    """
    import jieba

    text = (text or "").lower()
    tokens: List[str] = []
    for w in jieba.cut(text):
        w = w.strip().lower()
        if not w:
            continue
        if re.fullmatch(r"[\u4e00-\u9fff]+|[a-z0-9]+", w):
            tokens.append(w)
    return tokens


def _match_filter(meta: dict, filter: Optional[dict]) -> bool:
    """匹配 Chroma 的 where 过滤（支持精确相等、$and、$or）。"""
    if not filter:
        return True
    if "$and" in filter:
        return all(_match_filter(meta, f) for f in filter["$and"])
    if "$or" in filter:
        return any(_match_filter(meta, f) for f in filter["$or"])
    for key, val in filter.items():
        if meta.get(key) != val:
            return False
    return True


class ChromaRetriever:
    """基于 LangChain Chroma 封装的检索器（向量 + 混合检索）"""

    def __init__(self, embedding_function: Embeddings):
        self.embedding_function = embedding_function
        self._client = None
        # BM25 语料缓存：collection_name -> (count, [(id, text, metadata), ...])
        self._bm25_cache: dict = {}
        # parent-child 检测缓存：collection_name -> bool
        self._pc_cache: dict = {}

    # ───────────────────────── 基础向量检索 ─────────────────────────
    def get_vector_store(self, collection_name: str) -> Chroma:
        return Chroma(
            collection_name=collection_name,
            embedding_function=self.embedding_function,
            persist_directory=settings.CHROMA_PERSIST_DIR,
            client_settings=settings.get_chroma_settings(),
        )

    def get_retriever(
        self,
        collection_name: str,
        k: int = 10,
        score_threshold: float = 0.0,
        search_type: str = "similarity",
        filter: Optional[dict] = None,
    ):
        vector_store = self.get_vector_store(collection_name)
        search_kwargs = {"k": k, "score_threshold": score_threshold}
        if filter:
            search_kwargs["filter"] = filter
        return vector_store.as_retriever(
            search_type=search_type,
            search_kwargs=search_kwargs,
        )

    def similarity_search(
        self,
        collection_name: str,
        query: str,
        k: int = 10,
        filter: Optional[dict] = None,
    ) -> List[dict]:
        """直接进行相似度搜索"""
        vector_store = self.get_vector_store(collection_name)
        results = vector_store.similarity_search_with_score(query, k=k, filter=filter)
        return [
            {
                "id": doc.id,
                "document": doc.page_content,
                "metadata": doc.metadata,
                "distance": score,
            }
            for doc, score in results
        ]

    # ───────────────────────── 混合检索（核心） ─────────────────────────
    def _get_chroma_client(self):
        if self._client is None:
            import chromadb

            if settings.CHROMA_USE_HTTP:
                self._client = chromadb.HttpClient(
                    host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
                )
            else:
                self._client = chromadb.PersistentClient(
                    path=settings.CHROMA_PERSIST_DIR,
                    settings=settings.get_chroma_settings(),
                )
        return self._client

    def _detect_parent_child(self, collection_name: str) -> bool:
        """检测该集合是否使用父子分块（存在 chunk_type=parent 的文档）。集合级稳定属性，带缓存。"""
        cached = self._pc_cache.get(collection_name)
        if cached is not None:
            return cached
        try:
            coll = self._get_chroma_client().get_collection(collection_name)
            res = coll.get(where={"chunk_type": "parent"}, limit=1, include=[])
            has = bool(res.get("ids"))
        except Exception:
            has = False
        self._pc_cache[collection_name] = has
        return has

    def _bm25_search(
        self,
        collection_name: str,
        query: str,
        k: int,
        filter: Optional[dict] = None,
        exclude_parents: bool = False,
    ) -> List[dict]:
        """BM25 稀疏召回：以集合全量 chunk 为语料构建 BM25 索引（带缓存）。

        exclude_parents: 父子分块下，父块仅作最终返回内容、不参与稀疏召回，
        故构建语料时排除 chunk_type=parent 的条目（只保留 child 与无 chunk_type 的普通块）。
        """
        try:
            collection = self._get_chroma_client().get_collection(collection_name)
            count = collection.count()
        except Exception as e:
            logger.warning(f"BM25 语料加载失败（集合可能不存在）: {e}")
            return []

        cached = self._bm25_cache.get(collection_name)
        if cached is None or cached[0] != count:
            try:
                data = collection.get(include=["documents", "metadatas"])
                ids = data.get("ids") or []
                docs = data.get("documents") or []
                metas = data.get("metadatas") or []
                # 缓存完整语料（不过滤），排除 parent 在输出阶段按 exclude_parents 处理，
                # 避免不同 exclude 参数复用同一份缓存导致过滤失效。
                corpus = [
                    (ids[i], docs[i] or "", metas[i] or {})
                    for i in range(len(ids))
                ]
                self._bm25_cache[collection_name] = (count, corpus)
                logger.info(f"BM25 语料已构建: {collection_name} ({count} chunks)")
            except Exception as e:
                logger.warning(f"BM25 语料构建失败: {e}")
                return []
        else:
            corpus = cached[1]

        if not corpus:
            return []

        try:
            from rank_bm25 import BM25Okapi

            tokenized_corpus = [_tokenize(text) for _, text, _ in corpus]
            bm25 = BM25Okapi(tokenized_corpus)
            scores = bm25.get_scores(_tokenize(query))
        except Exception as e:
            logger.warning(f"BM25 打分失败: {e}")
            return []

        ranked_idx = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        results: List[dict] = []
        for i in ranked_idx:
            if scores[i] <= 0:
                continue
            cid, text, meta = corpus[i]
            # 父子分块：父块仅作最终返回内容，不参与稀疏召回
            if exclude_parents and (meta or {}).get("chunk_type") == "parent":
                continue
            if filter and not _match_filter(meta, filter):
                continue
            results.append(
                {
                    "id": cid,
                    "document": text,
                    "metadata": meta,
                    "lexical_score": float(scores[i]),
                }
            )
            if len(results) >= k:
                break
        return results

    @staticmethod
    def _rrf_fuse(result_lists: List[List[dict]], k: int, rrf_k: int = 60) -> List[dict]:
        """Reciprocal Rank Fusion：按排名倒数求和融合多路召回。"""
        merged: dict = {}
        for rl in result_lists:
            for rank, doc in enumerate(rl):
                did = doc.get("id")
                if did is None:
                    continue
                entry = merged.setdefault(
                    did,
                    {
                        "id": did,
                        "document": doc.get("document"),
                        "metadata": doc.get("metadata"),
                        "vector_score": 0.0,
                        "lexical_score": 0.0,
                        "_rrf": 0.0,
                    },
                )
                entry["_rrf"] += 1.0 / (rrf_k + rank + 1)
                if "vector_score" in doc:
                    entry["vector_score"] = doc["vector_score"]
                if "lexical_score" in doc:
                    entry["lexical_score"] = doc["lexical_score"]
        fused = sorted(merged.values(), key=lambda d: d["_rrf"], reverse=True)[:k]
        for d in fused:
            d.pop("_rrf", None)
        return fused

    @staticmethod
    def _weighted_fuse(
        result_lists: List[List[dict]],
        k: int,
        vector_weight: float,
        lexical_weight: float,
    ) -> List[dict]:
        """加权融合：对每路分数做 min-max 归一化后线性加权。"""

        def _norm(items, key):
            vals = [d.get(key, 0.0) or 0.0 for d in items]
            lo, hi = (min(vals), max(vals)) if vals else (0, 0)
            rng = (hi - lo) or 1.0
            return {d.get("id"): (d.get(key, 0.0) or 0.0 - lo) / rng for d in items}

        merged: dict = {}
        for rl, key, w in zip(
            result_lists, ["vector_score", "lexical_score"], [vector_weight, lexical_weight]
        ):
            norm = _norm(rl, key)
            for doc in rl:
                did = doc.get("id")
                if did is None:
                    continue
                entry = merged.setdefault(
                    did,
                    {
                        "id": did,
                        "document": doc.get("document"),
                        "metadata": doc.get("metadata"),
                        "vector_score": doc.get("vector_score", 0.0) or 0.0,
                        "lexical_score": doc.get("lexical_score", 0.0) or 0.0,
                        "_score": 0.0,
                    },
                )
                entry["_score"] += norm.get(did, 0.0) * w
        fused = sorted(merged.values(), key=lambda d: d["_score"], reverse=True)[:k]
        for d in fused:
            d.pop("_score", None)
        return fused

    def hybrid_search(
        self,
        collection_name: str,
        query: str,
        k: int = 10,
        filter: Optional[dict] = None,
        vector_k: Optional[int] = None,
        use_rrf: Optional[bool] = None,
        vector_weight: Optional[float] = None,
        lexical_weight: Optional[float] = None,
    ) -> List[dict]:
        """混合检索：向量召回 + BM25 稀疏召回，再融合。

        - 向量召回：语义相似（擅长 paraphrase / 概念匹配）
        - BM25 召回：词面精确匹配（擅长专有名词 / ID / 代码 / 短关键词）
        - 融合：默认 RRF（对分数尺度不敏感，鲁棒）；可切换为加权融合
        - 父子分块：检测后向量仅召回 child、BM25 排除 parent，融合结果映射回 parent 内容
        """
        vk = vector_k or max(k * settings.HYBRID_CANDIDATES_MULT, 20)

        # 父子分块检测：有 parent 块则启用 child 检索 + parent 映射
        has_pc = self._detect_parent_child(collection_name)
        if has_pc:
            pc_filter = {"chunk_type": "child"}
            vfilter = {"$and": [filter, pc_filter]} if filter else pc_filter
        else:
            vfilter = filter

        # 1) 向量召回（父子分块下仅召回 child）
        vector_results = self.similarity_search(
            collection_name, query, k=vk, filter=vfilter
        )
        for d in vector_results:
            d["vector_score"] = (
                round(1 - d["distance"], 4) if d.get("distance") is not None else 0.0
            )

        # 2) BM25 稀疏召回（父子分块下排除 parent）
        lexical_results = self._bm25_search(
            collection_name, query, k=vk, filter=filter, exclude_parents=has_pc
        )

        # 3) 融合
        use_rrf = settings.HYBRID_USE_RRF if use_rrf is None else use_rrf
        if use_rrf:
            fused = self._rrf_fuse([vector_results, lexical_results], k=k, rrf_k=settings.HYBRID_RRF_K)
        else:
            fused = self._weighted_fuse(
                [vector_results, lexical_results],
                k=k,
                vector_weight=settings.HYBRID_VECTOR_WEIGHT if vector_weight is None else vector_weight,
                lexical_weight=settings.HYBRID_LEXICAL_WEIGHT if lexical_weight is None else lexical_weight,
            )

        # 4) 父子分块：将命中的 child 映射回 parent 内容（最终返回给 LLM）
        if has_pc:
            fused = self._resolve_parents(collection_name, fused)

        logger.info(
            f"Hybrid search '{collection_name}': vector={len(vector_results)}, "
            f"bm25={len(lexical_results)}, fused={len(fused)} "
            f"(rrf={use_rrf}, parent_child={has_pc})"
        )
        return fused

    def _resolve_parents(self, collection_name: str, docs: List[dict]) -> List[dict]:
        """父子分块：用 child.metadata.parent_id 取父块内容替换 document，作为最终返回。"""
        parent_ids = []
        for d in docs:
            pid = (d.get("metadata") or {}).get("parent_id")
            if pid:
                parent_ids.append(pid)
        if not parent_ids:
            return docs
        try:
            coll = self._get_chroma_client().get_collection(collection_name)
            res = coll.get(
                ids=list(dict.fromkeys(parent_ids)),
                include=["documents", "metadatas"],
            )
            pmap = {}
            for i in range(len(res["ids"])):
                pmap[res["ids"][i]] = (res["documents"][i], res["metadatas"][i] or {})
        except Exception as e:
            logger.warning(f"Resolve parents failed, keep child content: {e}")
            return docs
        for d in docs:
            pid = (d.get("metadata") or {}).get("parent_id")
            if pid and pid in pmap:
                pcontent, _ = pmap[pid]
                d["document"] = pcontent
                # 保留 child 溯源信息，并标注已解析到父块
                d["metadata"] = {**d["metadata"], "resolved_parent": True}
        return docs
