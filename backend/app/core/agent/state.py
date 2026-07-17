"""Agent 工作流状态定义"""
from typing import Annotated, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """Agent 工作流状态"""
    messages: Annotated[list, add_messages]
    question: str
    rewritten_question: str
    kb_id: Optional[str]
    collection_name: Optional[str]
    documents: list[dict]
    filtered_documents: list[dict]
    generation: str
    citations: list[dict]
    retrieval_grade: str
    hallucination_grade: str
    needs_web_search: bool
    retry_count: int
    max_retries: int
    agent_thoughts: list[dict]
    tools_used: list[str]
    router_decision: str  # "retrieve" | "direct" | "web_search"
    system_extra: Optional[str]  # 注入的额外 system 上下文（如用户记忆）
