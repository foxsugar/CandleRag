"""LangGraph Agent 图定义（Phase 3：集成 LangFuse 追踪）"""
import json
import logging
import time
from typing import AsyncGenerator

from langgraph.graph import StateGraph, END
from app.core.agent.state import AgentState
from app.core.agent.nodes import (
    router_node,
    rewriter_node,
    retriever_node,
    doc_grader_node,
    generator_node,
    critic_node,
)
from app.core.rag.langfuse_tracing import get_tracer

logger = logging.getLogger(__name__)


def _route_after_router(state: AgentState) -> str:
    """路由决策：根据 router 输出决定下一步"""
    decision = state.get("router_decision", "direct")
    if decision == "retrieve":
        return "rewriter"
    else:
        # direct 或 web_search 直接到生成
        return "generator"


def _route_after_doc_grader(state: AgentState) -> str:
    """文档评分后：始终进入生成"""
    return "generator"


def _route_after_critic(state: AgentState) -> str:
    """质量评估后：通过则结束，否则重试"""
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 2)

    # 直接从 state 中最近一次 thinker 的 grade 判断
    # 简化：如果之前 critic 返回了 pass，我们就结束
    # 实际上我们通过检查 retry_count 来判断
    if retry_count >= max_retries:
        return END

    # 重试回到改写阶段
    return "rewriter"


def build_agent_graph() -> StateGraph:
    """构建 Agent 状态图

    流程：
    START → router → (retrieve) rewriter → retriever → doc_grader → generator → critic
                   → (direct)  generator → critic
    critic → END (pass) / rewriter (retry)
    """
    workflow = StateGraph(AgentState)

    # 添加节点
    workflow.add_node("router", router_node)
    workflow.add_node("rewriter", rewriter_node)
    workflow.add_node("retriever", retriever_node)
    workflow.add_node("doc_grader", doc_grader_node)
    workflow.add_node("generator", generator_node)
    workflow.add_node("critic", critic_node)

    # 入口
    workflow.set_entry_point("router")

    # router 条件路由
    workflow.add_conditional_edges(
        "router",
        _route_after_router,
        {
            "rewriter": "rewriter",
            "generator": "generator",
        },
    )


    # rewriter → retriever
    workflow.add_edge("rewriter", "retriever")

    # retriever → doc_grader
    workflow.add_edge("retriever", "doc_grader")

    # doc_grader → generator
    workflow.add_edge("doc_grader", "generator")

    # generator → critic
    workflow.add_edge("generator", "critic")

    # critic 条件路由
    workflow.add_conditional_edges(
        "critic",
        _route_after_critic,
        {
            "rewriter": "rewriter",
            END: END,
        },
    )



    return workflow


def compile_agent_graph():
    """编译 Agent 图并返回可执行对象"""
    workflow = build_agent_graph()
    return workflow.compile()


async def run_agent_stream(
    question: str,
    kb_id: str = None,
    collection_name: str = None,
    messages: list = None,
    model: str = None,
    temperature: float = 0.7,
    max_retries: int = 2,
    enable_web_search: bool = False,
    system_extra: str = None,
) -> AsyncGenerator[dict, None]:
    """运行 Agent 工作流并流式返回 SSE 事件

    通过 LangGraph 的 astream 逐步执行，在每个节点完成后 yield SSE 事件。

    Yields:
        dict: {"event": "thinking"|"tool_call"|"chunk"|"done"|"error", "data": str}
    """
    graph = compile_agent_graph()
    tracer = get_tracer()

    # Phase 3: 创建 LangFuse trace
    agent_trace = tracer.create_trace(
        name="agent_workflow",
        metadata={
            "question": question,
            "kb_id": kb_id,
            "model": model,
            "enable_web_search": enable_web_search,
        },
    )
    start_time = time.time()

    initial_state: AgentState = {
        "messages": messages or [],
        "question": question,
        "rewritten_question": "",
        "kb_id": kb_id,
        "collection_name": collection_name,
        "documents": [],
        "filtered_documents": [],
        "generation": "",
        "citations": [],
        "retrieval_grade": "",
        "hallucination_grade": "",
        "needs_web_search": enable_web_search,
        "retry_count": 0,
        "max_retries": max_retries,
        "agent_thoughts": [],
        "tools_used": [],
        "router_decision": "",
        "system_extra": system_extra or "",
    }

    # 状态累积器（合并 astream 各节点的部分更新）
    accumulated_state = dict(initial_state)

    try:
        # 使用 astream 逐步执行，同时累积状态
        async for chunk in graph.astream(initial_state, {"recursion_limit": 20}):
            for node_name, node_output in chunk.items():
                # 累积状态更新
                accumulated_state.update(node_output)

                # 发送 thinking 事件（agent_thoughts）
                if "agent_thoughts" in node_output:
                    for thought in node_output["agent_thoughts"]:
                        yield {
                            "event": "thinking",
                            "data": json.dumps(thought, ensure_ascii=False),
                        }

                # 发送 tool_call 事件
                if "tools_used" in node_output:
                    for tool_name in node_output["tools_used"]:
                        yield {
                            "event": "tool_call",
                            "data": json.dumps({
                                "tool": tool_name,
                                "node": node_name,
                            }, ensure_ascii=False),
                        }

                # 如果是 generator 节点，发送 chunk（非流式，分块发送模拟流式效果）
                if node_name == "generator" and "generation" in node_output:
                    gen = node_output["generation"]
                    chunk_size = 20
                    for i in range(0, len(gen), chunk_size):
                        yield {
                            "event": "chunk",
                            "data": json.dumps({"text": gen[i:i+chunk_size]}, ensure_ascii=False),
                        }

        # astream 完成后，从累积状态发送 done 事件
        latency_ms = int((time.time() - start_time) * 1000)
        done_data = {
            "generation": accumulated_state.get("generation", ""),
            "citations": accumulated_state.get("citations", []),
            "agent_trace": accumulated_state.get("agent_thoughts", []),
            "latency_ms": latency_ms,
        }

        # Phase 3: LangFuse trace 记录
        if agent_trace:
            try:
                agent_trace.update(
                    output=done_data,
                    latency=latency_ms / 1000,
                )
                tracer.flush()
            except Exception as e:
                logger.debug(f"LangFuse trace update failed: {e}")

        yield {
            "event": "done",
            "data": json.dumps(done_data, ensure_ascii=False),
        }

    except Exception as e:
        logger.error(f"Agent stream error: {e}", exc_info=True)

        if agent_trace:
            try:
                agent_trace.update(
                    output={"error": str(e)},
                    status="error",
                )
                tracer.flush()
            except Exception:
                pass

        yield {
            "event": "error",
            "data": json.dumps({"error": f"Agent 执行出错：{str(e)}"}, ensure_ascii=False),
        }
