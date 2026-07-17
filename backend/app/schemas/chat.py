from pydantic import BaseModel, Field
from typing import Optional, List


class AgentConfigSchema(BaseModel):
    """Agent 配置 schema"""
    enabled: bool = False
    max_retries: int = 2
    tools: List[str] = ["retriever"]
    enable_web_search: bool = False


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    kb_id: Optional[str] = None
    # ── P2-7: 跨知识库全局检索 ──
    # 传入 kb_ids 则跨这些知识库检索；search_all=True 则检索当前用户所有知识库。
    # 二者都未传时退化为单库（kb_id）。
    kb_ids: Optional[List[str]] = None
    search_all: bool = False
    message: str = Field(..., min_length=1, max_length=10000)
    model: str = "openai/deepseek-v3"
    temperature: float = 0.7
    stream: bool = True
    agent_config: Optional[AgentConfigSchema] = None
    # ── Phase 5: 显式策略选择（覆盖 Adaptive 自动选择）──
    # agent | rag | naive | graph | multi_agent | direct | web
    strategy: Optional[str] = None
    # A/B 测试稳定分配键（不传则使用 conversation_id 或匿名随机）
    ab_bucket_key: Optional[str] = None
    # ── P2-9: 通过分享链接访问知识库时携带的 token ──
    kb_share_token: Optional[str] = None


class Citation(BaseModel):
    chunk_id: str
    content: str
    document: str
    page: Optional[int] = None
    score: float


class AgentThought(BaseModel):
    step: str
    thought: str
    action: Optional[str] = None
    action_input: Optional[str] = None
    action_output: Optional[str] = None


class ChatResponse(BaseModel):
    message_id: str
    conversation_id: str
    content: str
    citations: List[Citation] = []
    tokens_input: int = 0
    tokens_output: int = 0
    latency_ms: int = 0
    agent_trace: List[AgentThought] = []


class ConversationCreate(BaseModel):
    title: str = "新对话"
    kb_id: Optional[str] = None
    agent_config: Optional[dict] = None


class ConversationResponse(BaseModel):
    id: str
    title: str
    kb_id: Optional[str] = None
    message_count: int
    token_count: int
    created_at: str
    updated_at: str


class ConversationDetail(ConversationResponse):
    messages: List = []


# ========== Agent 配置管理 Schema ==========

class AgentConfigCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    model_name: str = "openai/deepseek-v3"
    temperature: float = Field(default=0.7, ge=0, le=2.0)
    max_retries: int = Field(default=2, ge=0, le=10)
    tools: List[str] = ["retriever"]
    system_prompt: Optional[str] = None


class AgentConfigUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    model_name: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0, le=2.0)
    max_retries: Optional[int] = Field(default=None, ge=0, le=10)
    tools: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    is_active: Optional[bool] = None


class AgentConfigResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    model_name: str
    temperature: float
    max_retries: int
    tools: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    is_active: bool
    created_at: str
    updated_at: str
