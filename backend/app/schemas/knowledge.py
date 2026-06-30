from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class ChunkStrategy(BaseModel):
    chunk_size: int = 512
    chunk_overlap: int = 128
    separators: List[str] = ["\n\n", "\n", "。", "！", "？", "，", " ", ""]


class KnowledgeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    embedding_model: str = "BAAI/bge-large-zh-v1.5"
    chunk_strategy: Optional[ChunkStrategy] = None


class KnowledgeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    chunk_strategy: Optional[ChunkStrategy] = None
    is_active: Optional[bool] = None


class KnowledgeResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    embedding_model: str
    chunk_strategy: Optional[dict] = None
    chroma_collection: str
    vector_dimension: int
    is_active: bool
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True
