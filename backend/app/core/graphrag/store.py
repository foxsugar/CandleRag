"""GraphRAG 知识图谱存储（Phase 5: 高级演进）

使用 networkx 维护以「实体」为节点、「关系」为边的知识图谱，
并将图谱持久化为 JSON 文件（每个知识库一个文件）。
实体节点会关联其来源文档分片 ID，从而支持图遍历式检索增强。
"""
import json
import logging
import os
from typing import Optional

import networkx as nx

from app.config.settings import settings

logger = logging.getLogger(__name__)


class KnowledgeGraphStore:
    """基于 networkx 的知识图谱存储，按知识库集合名隔离并持久化到磁盘"""

    def __init__(self, graph_dir: Optional[str] = None):
        self.graph_dir = graph_dir or (
            settings.GRAPHRAG_DIR
            or os.path.join(settings.CHROMA_PERSIST_DIR or ".", "graphrag")
        )
        os.makedirs(self.graph_dir, exist_ok=True)

    def _path(self, collection_name: str) -> str:
        safe = collection_name.replace("/", "_").replace("\\", "_")
        return os.path.join(self.graph_dir, f"graph_{safe}.json")

    def _graph_key(self, collection_name: str) -> str:
        return collection_name

    def load(self, collection_name: str) -> nx.DiGraph:
        """加载（或新建）知识库对应的有向图"""
        path = self._path(collection_name)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return nx.node_link_graph(data, directed=True, multigraph=False)
            except Exception as e:
                logger.warning(f"加载图谱失败 {path}: {e}，将新建空图")
        return nx.DiGraph()

    def save(self, collection_name: str, graph: nx.DiGraph) -> None:
        """持久化图谱到磁盘"""
        path = self._path(collection_name)
        data = nx.node_link_data(graph)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"图谱已保存: {path}（节点={graph.number_of_nodes()}, 边={graph.number_of_edges()}）")

    def exists(self, collection_name: str) -> bool:
        return os.path.exists(self._path(collection_name))

    def delete(self, collection_name: str) -> None:
        path = self._path(collection_name)
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"已删除图谱文件: {path}")

    def upsert_entity(
        self,
        graph: nx.DiGraph,
        entity: str,
        chunk_ids: Optional[list] = None,
        entity_type: Optional[str] = None,
    ) -> None:
        """写入/更新实体节点（实体名统一小写，避免重复）"""
        key = entity.strip().lower()
        if not key:
            return
        if graph.has_node(key):
            node = graph.nodes[key]
            if chunk_ids:
                existing = set(node.get("chunk_ids", []))
                existing.update(chunk_ids)
                node["chunk_ids"] = list(existing)
            if entity_type and not node.get("entity_type"):
                node["entity_type"] = entity_type
        else:
            graph.add_node(key, label=entity, entity_type=entity_type, chunk_ids=list(chunk_ids or []))

    def add_relation(
        self,
        graph: nx.DiGraph,
        source: str,
        relation: str,
        target: str,
        chunk_id: Optional[str] = None,
    ) -> None:
        """写入有向关系边"""
        s = source.strip().lower()
        t = target.strip().lower()
        if not s or not t:
            return
        if not graph.has_node(s):
            graph.add_node(s, label=source, chunk_ids=[chunk_id] if chunk_id else [])
        if not graph.has_node(t):
            graph.add_node(t, label=target, chunk_ids=[chunk_id] if chunk_id else [])
        graph.add_edge(s, t, relation=relation, chunk_id=chunk_id)

    def get_related_chunk_ids(
        self,
        graph: nx.DiGraph,
        entities: list[str],
        max_hops: int = 2,
        top_k: int = 20,
    ) -> list[str]:
        """从给定实体出发做图遍历，收集相关分片 ID（按出现频次排序）"""
        from collections import Counter

        chunk_counter: Counter = Counter()
        visited = set()
        for ent in entities:
            key = ent.strip().lower()
            if not graph.has_node(key):
                continue
            # BFS 遍历
            frontier = [(key, 0)]
            seen = {key}
            while frontier:
                node, depth = frontier.pop(0)
                if node in visited:
                    continue
                visited.add(node)
                node_data = graph.nodes[node]
                for cid in node_data.get("chunk_ids", []):
                    if cid:
                        chunk_counter[cid] += 1
                if depth >= max_hops:
                    continue
                for nbr in list(graph.successors(node)) + list(graph.predecessors(node)):
                    if nbr not in seen:
                        seen.add(nbr)
                        frontier.append((nbr, depth + 1))

        # 按关联度排序返回
        return [cid for cid, _ in chunk_counter.most_common(top_k)]


# 进程级缓存（同一进程内复用已加载的图）
_store_instance: Optional[KnowledgeGraphStore] = None


def get_graph_store() -> KnowledgeGraphStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = KnowledgeGraphStore()
    return _store_instance
