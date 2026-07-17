import { ref, readonly } from 'vue'
import { useSSE } from './useSSE'
import { useChatStore } from '@/stores/chat'
import { getBase } from '@/api/client'

export interface ChatMsg {
  role: 'user' | 'assistant'
  content: string
  citations?: any[]
  agentThoughts?: any[]
  timestamp?: string
  messageId?: string
  error?: boolean
}

// 对话逻辑（纯前端，SSE 流式消费）
export function useChat() {
  const messages = ref<ChatMsg[]>([])
  const isGenerating = ref(false)
  const streamingContent = ref('')
  const currentConversationId = ref<string | null>(null)
  const sse = useSSE()
  const chat = useChatStore()
  let abortController: AbortController | null = null

  async function sendMessage(
    text: string,
    kbId?: string,
    useAgent = false,
    opts?: { kbIds?: string[]; searchAll?: boolean; kbShareToken?: string },
  ) {
    if (isGenerating.value || !text.trim()) return

    messages.value.push({ role: 'user', content: text, timestamp: new Date().toISOString() })
    isGenerating.value = true
    streamingContent.value = ''
    chat.resetAgentState()

    let fullContent = ''
    let finalCitations: any[] = []
    let finalAgentTrace: any[] = []

    const body: Record<string, unknown> = {
      conversation_id: currentConversationId.value,
      kb_id: kbId || null,
      message: text,
      model: 'openai/deepseek-v3',
      temperature: 0.7,
      stream: true,
    }
    // P2-7: 跨知识库全局检索
    if (opts?.searchAll) body.search_all = true
    else if (opts?.kbIds && opts.kbIds.length) body.kb_ids = opts.kbIds
    // P2-9: 分享链接访问时携带 token
    if (opts?.kbShareToken) body.kb_share_token = opts.kbShareToken
    if (useAgent) {
      body.agent_config = {
        enabled: true,
        max_retries: chat.agentMaxRetries,
        tools: ['retriever'],
        enable_web_search: chat.agentEnableWebSearch,
      }
    }

    abortController = sse.connect(`${getBase()}/chat/completions`, body, {
      onThinking: (data) => {
        if (data && typeof data === 'object') chat.addAgentThought(data)
      },
      onToolCall: (data) => {
        if (data && data.tool) chat.addToolCall(data)
      },
      onChunk: (t) => {
        fullContent += t
        streamingContent.value = fullContent
      },
      onDone: (data) => {
        currentConversationId.value = data.conversation_id
        finalCitations = data.citations || []
        finalAgentTrace = data.agent_trace || chat.agentThoughts
        messages.value.push({
          role: 'assistant',
          content: fullContent || data.generation || '',
          citations: finalCitations,
          agentThoughts: finalAgentTrace,
          timestamp: new Date().toISOString(),
          messageId: data.message_id,
        })
        streamingContent.value = ''
        isGenerating.value = false
        abortController = null
        chat.resetAgentState()
      },
      onError: (err) => {
        streamingContent.value = ''
        messages.value.push({
          role: 'assistant',
          content: `⚠️ 出错：${err.message}`,
          agentThoughts: chat.agentThoughts,
          error: true,
        })
        isGenerating.value = false
        abortController = null
        chat.resetAgentState()
      },
    })
  }

  function cancelGeneration() {
    abortController?.abort()
    if (streamingContent.value) {
      messages.value.push({ role: 'assistant', content: streamingContent.value, agentThoughts: chat.agentThoughts })
    }
    streamingContent.value = ''
    isGenerating.value = false
    abortController = null
    chat.resetAgentState()
  }

  function clearMessages() {
    messages.value = []
    currentConversationId.value = null
    chat.resetAgentState()
  }

  function loadMessages(msgs: ChatMsg[]) {
    messages.value = msgs
  }

  function setConversationId(id: string | null) {
    currentConversationId.value = id
  }

  return {
    messages: readonly(messages),
    isGenerating: readonly(isGenerating),
    streamingContent: readonly(streamingContent),
    currentConversationId: readonly(currentConversationId),
    sendMessage,
    cancelGeneration,
    clearMessages,
    loadMessages,
    setConversationId,
  }
}
