"""GraphRAG 图谱构建器（Phase 5: 高级演进）

从文档分片中抽取实体与关系，构建知识图谱。
LLM 输出 JSON 列表：[{"entity": "...", "type": "...", "relations": [{"relation": "...", "target": "..."}]}]
"""
import json
import logging
import re
from typing import Optional

from app.config.settings import settings
from app.core.graphrag.store import get_graph_store

logger = logging.getLogger(__name__)


EXTRACT_PROMPT = """你是一个知识图谱抽取专家。请从给定的文本片段中抽取关键实体（人物、组织、产品、概念、地点、事件等）以及它们之间的关系。

要求：
- 只抽取文本中明确提及的实体与关系，不要臆测
- 实体名称使用原文表述，去除多余修饰
- 关系用简洁的动词/名词短语描述（如"属于"、"导致"、"提供"、"包含"等）

请只返回 JSON 数组（不要包含 markdown 代码块）：
[
  {
    "entity": "实体名称",
    "type": "实体类型",
    "relations": [
      {"relation": "关系描述", "target": "目标实体名称"}
    ]
  }
]"""


async def _call_llm_json(messages: list[dict], model: Optional[str] = None) -> any:
    from litellm import acompletion

    kwargs = {
        "model": model or settings.DEFAULT_MODEL,
        "messages": messages,
        "temperature": 0.0,
        "response_format": {"type": "json_object"} if False else None,
        "api_key": settings.LITELLM_API_KEY,
        "api_base": settings.LITELLM_API_BASE,
    }
    # 不强制 json 模式（部分模型不支持），靠后处理解析
    kwargs["response_format"] = {"type": "json_object"}
    resp = await acompletion(**kwargs)
    raw = resp.choices[0].message.content or ""
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if len(lines) > 2 else lines)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"(\[.*\]|\{.*\})", raw, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        logger.warning(f"图谱抽取 JSON 解析失败: {raw[:200]}")
        return []


async def build_graph_from_chunks(
    collection_name: str,
    chunks: list[dict],
    model: Optional[str] = None,
    batch_size: int = 3,
) -> dict:
    """从文档分片构建（或增量更新）知识图谱

    Args:
        collection_name: Chroma 集合名（图谱隔离键）
        chunks: [{"chunk_id": "...", "content": "..."}, ...]
        model: 抽取用 LLM
        batch_size: 每次合并几个分片送给 LLM（减少调用次数）

    Returns:
        {"nodes": int, "edges": int, "processed_chunks": int}
    """
    store = get_graph_store()
    graph = store.load(collection_name)

    processed = 0
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i + batch_size]
        combined = "\n\n".join(
            f"[分片 {c.get('chunk_id', idx)}]\n{c.get('content', '')[:1500]}"
            for idx, c in enumerate(batch)
        )
        messages = [
            {"role": "system", "content": EXTRACT_PROMPT},
            {"role": "user", "content": combined},
        ]
        try:
            extracted = await _call_llm_json(messages, model)
        except Exception as e:
            logger.error(f"图谱抽取调用失败: {e}")
            extracted = []

        if not isinstance(extracted, list):
            # 模型可能返回 {"entities": [...]} 结构
            extracted = extracted.get("entities", []) if isinstance(extracted, dict) else []

        for item in extracted:
            if not isinstance(item, dict):
                continue
            entity = item.get("entity")
            if not entity:
                continue
            chunk_ids = [
                c.get("chunk_id") for c in batch
                if c.get("chunk_id")
            ]
            store.upsert_entity(graph, entity, chunk_ids=chunk_ids, entity_type=item.get("type"))
            for rel in item.get("relations", []) or []:
                if isinstance(rel, dict) and rel.get("target"):
                    store.add_relation(
                        graph,
                        entity,
                        rel.get("relation", "相关"),
                        rel.get("target"),
                        chunk_id=chunk_ids[0] if chunk_ids else None,
                    )
        processed += len(batch)

    store.save(collection_name, graph)
    return {
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "processed_chunks": processed,
    }


async def extract_query_entities(question: str, model: Optional[str] = None) -> list[str]:
    """从用户问题中抽取实体（用于图检索）"""
    prompt = """从用户问题中抽取用于知识图谱检索的关键实体（概念、产品、人物、地点等）。
只返回 JSON 数组，例如：["RAG", "向量数据库"]"""
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": f"问题：{question}"},
    ]
    try:
        result = await _call_llm_json(messages, model)
    except Exception as e:
        logger.error(f"问题实体抽取失败: {e}")
        return []
    if isinstance(result, list):
        return [str(x) for x in result if x]
    if isinstance(result, dict):
        return [str(x) for x in result.get("entities", []) if x]
    return []
