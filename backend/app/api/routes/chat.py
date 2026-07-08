"""聊天 API（SSE 流式输出）— Phase 2：支持 Agent 模式"""
import json
import logging
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_db, get_vector_store
from app.core.rag.pipeline import RAGPipeline
from app.core.rag.context_builder import build_context, build_rag_prompt
from app.core.rag.retriever import ChromaRetriever
from app.db.vector_store import VectorStoreManager
from app.db.models.knowledge import KnowledgeBase
from app.db.models.message import MessageRole
from app.schemas.chat import ChatRequest, AgentConfigSchema
from app.services.conversation_service import ConversationService
from app.config.settings import settings
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_llm_client():
    """获取 LiteLLM 客户端（懒加载）"""
    try:
        from litellm import completion
        return completion
    except ImportError:
        logger.warning("LiteLLM not available")
        return None


def _create_pipeline(db: AsyncSession, vector_store: VectorStoreManager) -> RAGPipeline:
    """创建 RAG Pipeline 实例"""
    from langchain_ollama import OllamaEmbeddings

    try:
        embedding_fn = OllamaEmbeddings(
            model=settings.EMBEDDING_MODEL,
            base_url=settings.OLLAMA_BASE_URL,
        )
        logger.info(f"Using OllamaEmbeddings with model={settings.EMBEDDING_MODEL}")
    except Exception as e:
        logger.warning(f"Failed to create OllamaEmbeddings: {e}")
        embedding_fn = None

    retriever = ChromaRetriever(embedding_function=embedding_fn) if embedding_fn else None
    pipeline = RAGPipeline(
        retriever=retriever,
        vector_store=vector_store,
        llm_client=_get_llm_client(),
    )
    return pipeline


@router.post("/completions")
async def chat_completions(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """SSE 流式聊天接口（支持 RAG 模式和 Agent 模式）"""
    conv_service = ConversationService(db)

    # 1. 获取或创建对话
    conversation_id = request.conversation_id
    if conversation_id:
        conv = await conv_service.get_by_id(conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="对话不存在")
    else:
        agent_config_dict = request.agent_config.model_dump() if request.agent_config else None
        conv = await conv_service.create(
            title=request.message[:50] + ("..." if len(request.message) > 50 else ""),
            kb_id=request.kb_id,
            agent_config=agent_config_dict,
        )
        conversation_id = conv.id

    # 2. 保存用户消息
    await conv_service.add_message(
        conversation_id=conversation_id,
        role=MessageRole.user,
        content=request.message,
    )

    # 3. 获取历史消息
    history = await conv_service.get_history_messages(conversation_id, limit=10)

    # 4. 如果指定了知识库，获取 Chroma 集合名
    collection_name = None
    if request.kb_id:
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == request.kb_id)
        )
        kb = result.scalar_one_or_none()
        if kb:
            collection_name = kb.chroma_collection

    # 5. 判断是否启用 Agent 模式
    agent_config = request.agent_config
    use_agent = agent_config is not None and agent_config.enabled

    if use_agent:
        return await _handle_agent_mode(
            request, conversation_id, collection_name, history, conv_service
        )
    else:
        return await _handle_rag_mode(
            request, conversation_id, collection_name, db, vector_store, conv_service
        )


async def _handle_agent_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_name: Optional[str],
    history: list,
    conv_service: ConversationService,
):
    """Agent 模式处理（Phase 2）"""
    from app.core.agent import run_agent_stream

    agent_cfg = request.agent_config

    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []
        agent_trace = []

        try:
            # 转换历史消息格式
            history_messages = []
            for msg in history:
                history_messages.append({
                    "role": msg['role'],
                    "content": msg['content']or "",
                })

            # 运行 Agent 工作流
            async for event in run_agent_stream(
                question=request.message,
                kb_id=request.kb_id,
                collection_name=collection_name,
                messages=history_messages,
                model=request.model,
                temperature=request.temperature,
                max_retries=agent_cfg.max_retries if agent_cfg else 2,
                enable_web_search=agent_cfg.enable_web_search if agent_cfg else False,
            ):
                event_type = event.get("event", "")

                if event_type == "thinking":
                    # 收集 agent_thoughts
                    data = json.loads(event["data"])
                    agent_trace.append(data)

                elif event_type == "tool_call":
                    pass  # tool_call 信息已在 thinking 中包含

                elif event_type == "chunk":
                    data = json.loads(event["data"])
                    full_content += data.get("text", "")

                elif event_type == "done":
                    data = json.loads(event["data"])
                    citations = data.get("citations", [])
                    if not full_content:
                        full_content = data.get("generation", "")

                yield event

            # 如果 done 事件中没有 generation，以 chunk 形式补充
            if not full_content:
                logger.warning("Agent didn't produce any content")

        except Exception as e:
            logger.error(f"Agent chat error: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": json.dumps({"error": f"Agent 处理请求时出错：{str(e)}"}),
            }
            return

        # --- 保存 assistant 消息 ---
        latency_ms = int((time.time() - start_time) * 1000)
        tokens_input = len(request.message) // 4
        tokens_output = len(full_content) // 4

        await conv_service.add_message(
            conversation_id=conversation_id,
            role=MessageRole.assistant,
            content=full_content,
            citations=citations,
            agent_trace=agent_trace,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_ms=latency_ms,
            model_name=request.model,
        )

    return EventSourceResponse(event_generator())


async def _handle_rag_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_name: Optional[str],
    db: AsyncSession,
    vector_store: VectorStoreManager,
    conv_service: ConversationService,
):
    """RAG 模式处理（Phase 1 保留）"""
    pipeline = _create_pipeline(db, vector_store)

    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []
        tokens_input = 0
        tokens_output = 0

        try:
            # --- 检索阶段 ---
            if collection_name:
                yield {"event": "thinking", "data": json.dumps({"thought": "正在检索相关知识库..."})}

                docs = await pipeline.retrieve(request.message, collection_name)
                context = build_context(docs)

                if docs:
                    yield {
                        "event": "tool_call",
                        "data": json.dumps({
                            "tool": "retriever",
                            "input": request.message,
                            "result": f"检索到 {len(docs)} 篇相关文档",
                        }),
                    }
                    citations = [
                        {
                            "chunk_id": d.get("id", ""),
                            "content": d.get("document", d.get("content", ""))[:200],
                            "document": d.get("metadata", {}).get("filename", "未知"),
                            "page": d.get("metadata", {}).get("page_num"),
                            "score": round(1 - d.get("distance", 0), 4),
                        }
                        for d in docs[:5]
                    ]
                else:
                    context = ""
                    yield {
                        "event": "thinking",
                        "data": json.dumps({"thought": "未检索到相关文档，将直接回答..."}),
                    }
            else:
                context = ""
                yield {"event": "thinking", "data": json.dumps({"thought": "未指定知识库，将直接回答..."})}

            # --- 生成阶段（流式）---
            if pipeline.llm_client:
                messages = build_rag_prompt(request.message, context)
                tokens_input = sum(len(m["content"]) for m in messages) // 4

                from litellm import acompletion

                response = await acompletion(
                    model=request.model,
                    messages=messages,
                    temperature=request.temperature,
                    stream=True,
                    api_key=settings.LITELLM_API_KEY,
                    api_base=settings.LITELLM_API_BASE,
                )

                async for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        full_content += delta.content
                        tokens_output += 1
                        yield {"event": "chunk", "data": json.dumps({"text": delta.content})}
            else:
                if context:
                    full_content = f"检索到以下相关信息：\n\n{context[:1000]}"
                else:
                    full_content = "请在环境变量中配置 LITELLM_API_KEY 以启用 AI 回答。"
                yield {"event": "chunk", "data": json.dumps({"text": full_content})}

        except Exception as e:
            logger.error(f"Chat error: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": json.dumps({"error": f"处理请求时出错：{str(e)}"}),
            }
            return

        # --- 完成事件 ---
        latency_ms = int((time.time() - start_time) * 1000)

        await conv_service.add_message(
            conversation_id=conversation_id,
            role=MessageRole.assistant,
            content=full_content,
            citations=citations,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_ms=latency_ms,
            model_name=request.model,
        )

        yield {
            "event": "done",
            "data": json.dumps({
                "message_id": "",
                "conversation_id": conversation_id,
                "citations": citations,
                "tokens_input": tokens_input,
                "tokens_output": tokens_output,
                "latency_ms": latency_ms,
            }),
        }

    return EventSourceResponse(event_generator())


@router.get("/conversations")
async def list_conversations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取对话列表"""
    conv_service = ConversationService(db)
    items, total = await conv_service.get_list(skip=skip, limit=limit)
    return {
        "items": [
            {
                "id": conv.id,
                "title": conv.title,
                "kb_id": conv.kb_id,
                "message_count": conv.message_count,
                "token_count": conv.token_count,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            }
            for conv in items
        ],
        "total": total,
    }


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取对话详情（含消息列表）"""
    conv_service = ConversationService(db)
    conv = await conv_service.get_by_id(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="对话不存在")

    messages = await conv_service.get_messages(conversation_id)
    return {
        "id": conv.id,
        "title": conv.title,
        "kb_id": conv.kb_id,
        "message_count": conv.message_count,
        "token_count": conv.token_count,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role.value,
                "content": msg.content,
                "citations": msg.citations or [],
                "agent_trace": msg.agent_trace or [],
                "tokens_input": msg.tokens_input,
                "tokens_output": msg.tokens_output,
                "latency_ms": msg.latency_ms,
                "model_name": msg.model_name,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
):
    """删除对话"""
    conv_service = ConversationService(db)
    success = await conv_service.delete(conversation_id)
    if not success:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"message": "对话已删除"}
