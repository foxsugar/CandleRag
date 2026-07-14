"""将项目现有的 LiteLLM / Ollama 适配为 ragas 可用的 LLM 与 Embeddings（Phase 5）

ragas 通过 LangChain 包装器接入外部模型：
- 评判 LLM：复用 LiteLLM 暴露的 OpenAI 兼容端点（LITELLM_API_BASE + LITELLM_API_KEY）
- 嵌入模型：复用 Ollama 的 bge-m3（用于 answer_relevancy / context_recall）
"""
import logging

from app.config.settings import settings

logger = logging.getLogger(__name__)


def get_evaluation_llm():
    """返回 ragas 可用的评判 LLM 包装器"""
    from langchain_openai import ChatOpenAI
    from ragas.llms import LangchainLLMWrapper

    model = settings.EVAL_LLM_MODEL or settings.DEFAULT_MODEL
    # ChatOpenAI 直接打到第三方 OpenAI 兼容端点（如 dashscope），
    # 需去掉 litellm 风格的 "openai/" 前缀，否则 dashscope 会报模型不存在。
    if model.startswith("openai/"):
        model = model[len("openai/"):]
    llm = ChatOpenAI(
        model=model,
        temperature=0,
        api_key=settings.LITELLM_API_KEY,
        base_url=settings.LITELLM_API_BASE,
        max_retries=2,
    )
    logger.info(f"Ragas evaluator LLM: {model} (base={settings.LITELLM_API_BASE})")
    return LangchainLLMWrapper(llm)


def get_evaluation_embeddings():
    """返回 ragas 可用的嵌入模型包装器"""
    from langchain_ollama import OllamaEmbeddings
    from ragas.embeddings import LangchainEmbeddingsWrapper

    model = settings.EVAL_EMBEDDING_MODEL or settings.EMBEDDING_MODEL
    emb = OllamaEmbeddings(model=model, base_url=settings.OLLAMA_BASE_URL)
    logger.info(f"Ragas evaluator embeddings: {model} (base={settings.OLLAMA_BASE_URL})")
    return LangchainEmbeddingsWrapper(emb)
