"""Multi-Agent 协作：Supervisor + Specialist（Phase 5: 高级演进）

Supervisor 负责规划与调度：根据问题决定需要哪些 Specialist 参与，
依次（或并行）调用，最后综合各 Specialist 的结果生成最终答案。

Specialist 类型：
- retrieval : 知识库检索专家
- web       : 外部知识专家
- analysis  : 深度分析专家

使用 LangGraph 编排：supervisor → (specialist)* → synthesizer → END
"""
import json
import logging
import time
from typing import Annotated, Optional, AsyncGenerator
from typing_extensions import TypedDict

from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from app.config.settings import settings
from app.core.agent.specialists import (
    retrieval_specialist,
    web_specialist,
    analysis_specialist,
)
from app.core.rag.langfuse_tracing import get_tracer

logger = logging.getLogger(__name__)


class MultiAgentState(TypedDict):
    messages: Annotated[list, add_messages]
    question: str
    collection_name: Optional[str]
    model: Optional[str]
    plan: list[str]                       # 待执行的 specialist 列表
    specialist_outputs: dict              # specialist -> 输出文本
    final_answer: str
    agent_thoughts: list[dict]
    tools_used: list[str]
    system_extra: Optional[str]


SUPERVISOR_PROMPT = """你是一个多智能体调度主管（Supervisor）。请分析用户问题，决定需要哪些专家（Specialist）协作完成。

可选专家：
- retrieval : 知识库检索专家（问题涉及私有知识库内容时使用）
- web       : 外部知识专家（需要通用/最新外部知识时使用）
- analysis  : 深度分析专家（需要对比、归因、总结、综合多来源时使用）

请只返回 JSON：
{"plan": ["retrieval", "analysis"], "reason": "简短理由"}

规则：
- 涉及知识库优先包含 retrieval
- 需要综合多个来源或深入分析时包含 analysis
- 仅简单闲聊可返回空 plan: {"plan": [], "reason": "..."}"""


async def _supervisor_plan(question: str, has_kb: bool) -> tuple[list, str]:
    messages = [
        {"role": "system", "content": SUPERVISOR_PROMPT},
        {"role": "user", "content": f"问题：{question}\n知识库可用：{'是' if has_kb else '否'}"},
    ]
    try:
        from litellm import acompletion
        resp = await acompletion(
            model=settings.DEFAULT_MODEL,
            messages=messages,
            temperature=0.0,
            response_format={"type": "json_object"},
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if len(lines) > 2 else lines)
        result = json.loads(raw)
        plan = result.get("plan", [])
        if not isinstance(plan, list):
            plan = []
        # 无知识库时移除 retrieval
        if not has_kb:
            plan = [p for p in plan if p != "retrieval"]
        valid = [p for p in plan if p in ("retrieval", "web", "analysis")]
        return valid, result.get("reason", "")
    except Exception as e:
        logger.warning(f"Supervisor 规划失败，默认检索: {e}")
        return (["retrieval"] if has_kb else ["web"]), "兜底"


# ========== 节点 ==========

async def supervisor_node(state: MultiAgentState) -> dict:
    # 若尚未规划，则规划；否则根据 plan 决定下一步
    plan = state.get("plan")
    if plan is None:
        has_kb = bool(state.get("collection_name"))
        plan, reason = await _supervisor_plan(state["question"], has_kb)
        thought = {
            "step": "Supervisor",
            "thought": f"规划专家：{', '.join(plan) if plan else '无需专家，直接回答'}",
            "action": "规划",
            "action_input": state["question"],
            "action_output": reason,
        }
        return {"plan": plan, "agent_thoughts": [thought]}
    return {}


async def retrieval_node(state: MultiAgentState) -> dict:
    out = await retrieval_specialist(state["question"], state.get("collection_name"), state.get("model"))
    return {
        "plan": (state.get("plan") or [])[1:],
        "specialist_outputs": {**state.get("specialist_outputs", {}), "retrieval": out},
        "tools_used": list(state.get("tools_used", [])) + ["retrieval"],
        "agent_thoughts": [{
            "step": "Retrieval Specialist",
            "thought": "执行知识库检索并提取关键事实",
            "action": "检索",
            "action_input": state["question"],
            "action_output": out[:200],
        }],
    }


async def web_node(state: MultiAgentState) -> dict:
    out = await web_specialist(state["question"], state.get("model"))
    return {
        "plan": (state.get("plan") or [])[1:],
        "specialist_outputs": {**state.get("specialist_outputs", {}), "web": out},
        "tools_used": list(state.get("tools_used", [])) + ["web"],
        "agent_thoughts": [{
            "step": "Web Specialist",
            "thought": "获取外部知识",
            "action": "外部检索",
            "action_input": state["question"],
            "action_output": out[:200],
        }],
    }


async def analysis_node(state: MultiAgentState) -> dict:
    materials = [v for k, v in state.get("specialist_outputs", {}).items() if k != "analysis"]
    out = await analysis_specialist(state["question"], materials, state.get("model"))
    return {
        "plan": (state.get("plan") or [])[1:],
        "specialist_outputs": {**state.get("specialist_outputs", {}), "analysis": out},
        "tools_used": list(state.get("tools_used", [])) + ["analysis"],
        "agent_thoughts": [{
            "step": "Analysis Specialist",
            "thought": "综合材料做深度分析",
            "action": "分析",
            "action_input": state["question"],
            "action_output": out[:200],
        }],
    }


async def synthesizer_node(state: MultiAgentState) -> dict:
    outputs = state.get("specialist_outputs", {})
    if not outputs:
        # 无专家参与，直接回答
        from app.core.agent.specialists import _call_llm
        sys_direct = "你是智能问答助手，请直接回答用户问题。"
        if state.get("system_extra"):
            sys_direct = f"{sys_direct}\n\n{state['system_extra']}"
        answer = await _call_llm([
            {"role": "system", "content": sys_direct},
            {"role": "user", "content": state["question"]},
        ], state.get("model"))
    else:
        parts = "\n\n".join(f"【{k}】\n{v}" for k, v in outputs.items())
        from app.core.agent.specialists import _call_llm
        sys_syn = "你是答案综合官。请基于各专家提供的材料，给出最终、准确、结构化的回答，并标注信息来源类型。"
        if state.get("system_extra"):
            sys_syn = f"{sys_syn}\n\n{state['system_extra']}"
        answer = await _call_llm([
            {"role": "system", "content": sys_syn},
            {"role": "user", "content": f"用户问题：{state['question']}\n\n专家材料：\n{parts}"},
        ], state.get("model"))

    return {
        "final_answer": answer,
        "agent_thoughts": [{
            "step": "Synthesizer",
            "thought": "综合各专家结果生成最终答案",
            "action": "综合生成",
            "action_input": state["question"],
            "action_output": answer[:200],
        }],
    }


def _route_after_supervisor(state: MultiAgentState) -> str:
    plan = state.get("plan") or []
    if not plan:
        return "synthesizer"
    return plan[0]


def build_multi_agent_graph():
    """构建多 Agent 图：supervisor 规划，specialist 依次执行（各自消费 plan），最后 synthesizer 综合"""
    workflow = StateGraph(MultiAgentState)
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("retrieval", retrieval_node)
    workflow.add_node("web", web_node)
    workflow.add_node("analysis", analysis_node)
    workflow.add_node("synthesizer", synthesizer_node)

    workflow.set_entry_point("supervisor")

    workflow.add_conditional_edges(
        "supervisor",
        _route_after_supervisor,
        {
            "retrieval": "retrieval",
            "web": "web",
            "analysis": "analysis",
            "synthesizer": "synthesizer",
        },
    )
    for sp in ("retrieval", "web", "analysis"):
        workflow.add_edge(sp, "supervisor")
    workflow.add_edge("synthesizer", END)

    return workflow


def compile_multi_agent_graph():
    return build_multi_agent_graph().compile()


async def run_multi_agent_stream(
    question: str,
    kb_id: Optional[str] = None,
    collection_name: Optional[str] = None,
    messages: list = None,
    model: Optional[str] = None,
    max_retries: int = 2,
    system_extra: str = None,
) -> AsyncGenerator[dict, None]:
    """运行多 Agent 工作流并流式返回 SSE 事件"""
    graph = compile_multi_agent_graph()
    tracer = get_tracer()
    agent_trace = tracer.create_trace(name="multi_agent", metadata={"question": question, "kb_id": kb_id}) if tracer else None
    start = time.time()

    initial: MultiAgentState = {
        "messages": messages or [],
        "question": question,
        "collection_name": collection_name,
        "model": model,
        "plan": None,             # supervisor 中首次规划
        "specialist_outputs": {},
        "final_answer": "",
        "agent_thoughts": [],
        "tools_used": [],
        "system_extra": system_extra or "",
    }
    accumulated = dict(initial)

    try:
        async for chunk in graph.astream(initial, {"recursion_limit": 25}):
            for node_name, node_output in chunk.items():
                accumulated.update(node_output)
                if "agent_thoughts" in node_output:
                    for t in node_output["agent_thoughts"]:
                        yield {"event": "thinking", "data": json.dumps(t, ensure_ascii=False)}
                if "tools_used" in node_output:
                    for tool in node_output["tools_used"]:
                        yield {"event": "tool_call", "data": json.dumps({"tool": tool, "node": node_name}, ensure_ascii=False)}

        final = accumulated.get("final_answer", "")
        # 分块发送
        for i in range(0, len(final), 20):
            yield {"event": "chunk", "data": json.dumps({"text": final[i:i+20]}, ensure_ascii=False)}

        latency = int((time.time() - start) * 1000)
        yield {
            "event": "done",
            "data": json.dumps({
                "generation": final,
                "citations": [],
                "agent_trace": accumulated.get("agent_thoughts", []),
                "latency_ms": latency,
            }, ensure_ascii=False),
        }
        if agent_trace:
            try:
                agent_trace.update(output={"generation": final}, latency=latency / 1000)
                tracer.flush()
            except Exception:
                pass
    except Exception as e:
        logger.error(f"Multi-agent error: {e}", exc_info=True)
        yield {"event": "error", "data": json.dumps({"error": f"多 Agent 执行出错：{str(e)}"})}
