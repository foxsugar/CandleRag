"""LangFuse 全链路追踪集成（Phase 3）"""
import logging
from contextlib import contextmanager
from typing import Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)


class LangFuseTracer:
    """LangFuse 追踪管理器

    提供 LLM 调用追踪、span 管理、成本记录等功能。
    如果 LANGFUSE 未配置（key 为空），则静默跳过追踪。
    """

    def __init__(self):
        self._langfuse = None
        self._enabled = False
        self._init_langfuse()

    def _init_langfuse(self):
        """初始化 LangFuse 客户端"""
        pk = settings.LANGFUSE_PUBLIC_KEY
        sk = settings.LANGFUSE_SECRET_KEY
        if not pk or not sk:
            logger.info("LangFuse not configured (keys empty), tracing disabled")
            return

        try:
            from langfuse import Langfuse
            self._langfuse = Langfuse(
                public_key=pk,
                secret_key=sk,
                host=settings.LANGFUSE_HOST,
            )
            self._enabled = True
            logger.info(f"LangFuse initialized: host={settings.LANGFUSE_HOST}")
            # 启用 LiteLLM 原生 langfuse 回调（全局），自动记录每次 completion 的真实 token/延迟。
            # 注意：不能把 LangChain 的 CallbackHandler 传给 litellm 的 callbacks= 参数，
            # 否则构造请求时会因无法 JSON 序列化而崩溃（LangchainCallbackHandler is not JSON serializable）。
            try:
                import os
                import litellm

                # 强制赋值（而非 setdefault），确保 litellm 原生 langfuse 客户端
                # 一定使用配置里的正确 host/key，避免 shell 残留的旧环境变量导致
                # 数据发往错误区域（如默认 EU 的 cloud.langfuse.com）。
                os.environ["LANGFUSE_PUBLIC_KEY"] = pk
                os.environ["LANGFUSE_SECRET_KEY"] = sk
                os.environ["LANGFUSE_HOST"] = settings.LANGFUSE_HOST
                if "langfuse" not in litellm.success_callback:
                    litellm.success_callback.append("langfuse")
                if "langfuse" not in litellm.failure_callback:
                    litellm.failure_callback.append("langfuse")
                logger.info("LiteLLM native LangFuse callbacks enabled")
            except Exception as e:
                logger.warning(f"Failed to enable LiteLLM langfuse callbacks: {e}")
        except ImportError:
            logger.warning("langfuse package not installed, tracing disabled")
        except Exception as e:
            logger.warning(f"LangFuse init failed: {e}")
            self._langfuse = None
            self._enabled = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get_handler(self):
        """获取 LangFuse callback handler（用于 LangChain 集成）"""
        if not self._enabled or not self._langfuse:
            return None
        try:
            from langfuse.callback import CallbackHandler
            return CallbackHandler(
                public_key=settings.LANGFUSE_PUBLIC_KEY,
                secret_key=settings.LANGFUSE_SECRET_KEY,
                host=settings.LANGFUSE_HOST,
            )
        except Exception as e:
            logger.warning(f"Failed to create LangFuse handler: {e}")
            return None

    def trace_llm_call(
        self,
        model: str,
        messages: list,
        response: str,
        tokens_input: int = 0,
        tokens_output: int = 0,
        latency_ms: int = 0,
        metadata: Optional[dict] = None,
    ):
        """手动记录一次 LLM 调用追踪

        当不使用 LangChain Callback 时（如直接调用 LiteLLM），
        可以用此方法手动记录追踪信息。
        """
        if not self._enabled or not self._langfuse:
            return

        try:
            generation = self._langfuse.generation(
                name="llm-call",
                model=model,
                input=messages,
                output=response,
                usage={
                    "input": tokens_input,
                    "output": tokens_output,
                    "unit": "TOKENS",
                },
                metadata=metadata or {},
            )
            generation.end()
        except Exception as e:
            logger.debug(f"LangFuse trace_llm_call failed: {e}")

    def create_trace(self, name: str, metadata: Optional[dict] = None):
        """创建一个新的 trace（用于 Agent 工作流追踪）"""
        if not self._enabled or not self._langfuse:
            return None
        try:
            return self._langfuse.trace(
                name=name,
                metadata=metadata or {},
            )
        except Exception as e:
            logger.debug(f"LangFuse create_trace failed: {e}")
            return None

    def flush(self):
        """强制刷新追踪数据到后端"""
        if self._enabled and self._langfuse:
            try:
                self._langfuse.flush()
            except Exception as e:
                logger.debug(f"LangFuse flush failed: {e}")


# ── LiteLLM 回调集成 ──────────────────────────────────────────

def get_litellm_callbacks():
    """返回 LiteLLM 调用时附加的回调列表。

    当前 LangFuse 追踪通过 litellm 原生回调（在 LangFuseTracer 初始化时全局注册）
    实现，无需在每次调用时传入 handler，因此这里返回空列表。
    早期版本曾把 LangChain 的 CallbackHandler 传给 litellm 的 callbacks= 参数，
    会因无法 JSON 序列化而崩溃，故改为原生集成。
    """
    return []


# 全局单例
_tracer: Optional[LangFuseTracer] = None


def get_tracer() -> LangFuseTracer:
    global _tracer
    if _tracer is None:
        _tracer = LangFuseTracer()
    return _tracer
