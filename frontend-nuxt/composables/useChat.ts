import { ref, readonly, watch } from 'vue'
import { useSSE } from '~/composables/useSSE'
import { useChatStore } from '~/stores/chatStore'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: any[]
  agentThoughts?: any[]
  timestamp?: string
  messageId?: string
}

export function useChat() {
  const messages = ref<ChatMessage[]>([])
  const isGenerating = ref(false)
  const streamingContent = ref('')
  const currentConversationId = ref<string | null>(null)
  const sse = useSSE()
  const chatStore = useChatStore()
  let abortController: AbortController | null = null

  // Agent thoughts 收集
  const agentThoughts = ref<any[]>([])

  async function sendMessage(text: string, kbId?: string, useAgent = false) {
    if (isGenerating.value) return

    // 添加用户消息
    messages.value.push({
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    })

    isGenerating.value = true
    streamingContent.value = ''
    agentThoughts.value = []
    chatStore.resetAgentState()
    let fullContent = ''
    let finalCitations: any[] = []
    let finalAgentTrace: any[] = []

    const { public: { apiBase } } = useRuntimeConfig()

    const body: Record<string, unknown> = {
      conversation_id: currentConversationId.value,
      kb_id: kbId || null,
      message: text,
      model: 'openai/deepseek-r1',
      temperature: 0.7,
      stream: true,
    }

    // Agent 模式下添加 agent_config
    if (useAgent) {
      body.agent_config = {
        enabled: true,
        max_retries: chatStore.agentMaxRetries,
        tools: ['retriever'],
        enable_web_search: chatStore.agentEnableWebSearch,
      }
    }

    abortController = sse.connect(
      `${apiBase}/chat/completions`,
      body,
      {
        onThinking: (data) => {
          // Agent 模式下 data 是完整的 thought 对象
          if (data && typeof data === 'object') {
            agentThoughts.value.push(data)
            chatStore.addAgentThought(data)
          }
        },
        onToolCall: (data) => {
          if (data && data.tool) {
            chatStore.addToolCall(data)
          }
        },
        onChunk: (chunkText) => {
          fullContent += chunkText
          streamingContent.value = fullContent
        },
        onDone: (data) => {
          currentConversationId.value = data.conversation_id
          finalCitations = data.citations || []
          finalAgentTrace = data.agent_trace || agentThoughts.value

          // 添加 AI 消息（包含 message_id 用于反馈）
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
          chatStore.resetAgentState()
        },
        onError: (error) => {
          console.error('SSE Error:', error)
          streamingContent.value = ''
          messages.value.push({
            role: 'assistant',
            content: `错误：${error.message}`,
            agentThoughts: agentThoughts.value,
          })
          isGenerating.value = false
          abortController = null
          chatStore.resetAgentState()
        },
      }
    )
  }

  function cancelGeneration() {
    abortController?.abort()
    if (streamingContent.value) {
      messages.value.push({
        role: 'assistant',
        content: streamingContent.value,
        agentThoughts: agentThoughts.value,
      })
    }
    streamingContent.value = ''
    isGenerating.value = false
    abortController = null
    chatStore.resetAgentState()
  }

  function clearMessages() {
    messages.value = []
    currentConversationId.value = null
    agentThoughts.value = []
    chatStore.resetAgentState()
  }

  return {
    messages: readonly(messages),
    isGenerating: readonly(isGenerating),
    streamingContent: readonly(streamingContent),
    currentConversationId: readonly(currentConversationId),
    agentThoughts: readonly(agentThoughts),
    sendMessage,
    cancelGeneration,
    clearMessages,
  }
}
