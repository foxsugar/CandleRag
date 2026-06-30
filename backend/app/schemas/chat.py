from pydantic import BaseModel, Field
from typing import Optional, List


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    kb_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=10000)
    model: str = "openai/deepseek-r1"
    temperature: float = 0.7
    stream: bool = True
    agent_config: Optional[dict] = None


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
