import { ref, readonly } from 'vue'
import { useSSE } from '~/composables/useSSE'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: any[]
  agentThoughts?: any[]
  timestamp?: string
}

export function useChat() {
  const messages = ref<ChatMessage[]>([])
  const isGenerating = ref(false)
  const streamingContent = ref('')
  const currentConversationId = ref<string | null>(null)
  const sse = useSSE()
  let abortController: AbortController | null = null

  async function sendMessage(text: string, kbId?: string) {
    if (isGenerating.value) return

    // 添加用户消息
    messages.value.push({
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    })

    isGenerating.value = true
    streamingContent.value = ''
    let fullContent = ''
    let finalCitations: any[] = []

    const { public: { apiBase } } = useRuntimeConfig()

    abortController = sse.connect(
      `${apiBase}/chat/completions`,
      {
        conversation_id: currentConversationId.value,
        kb_id: kbId || null,
        message: text,
        model: 'openai/deepseek-r1',
        temperature: 0.7,
        stream: true,
      },
      {
        onThinking: (thought) => {
          // 可更新思考过程 UI
        },
        onToolCall: (data) => {
          // 可更新工具调用 UI
        },
        onChunk: (chunkText) => {
          fullContent += chunkText
          streamingContent.value = fullContent
        },
        onDone: (data) => {
          currentConversationId.value = data.conversation_id
          finalCitations = data.citations || []

          // 添加 AI 消息
          messages.value.push({
            role: 'assistant',
            content: fullContent,
            citations: finalCitations,
            agentThoughts: data.agent_trace || [],
            timestamp: new Date().toISOString(),
          })

          streamingContent.value = ''
          isGenerating.value = false
          abortController = null
        },
        onError: (error) => {
          console.error('SSE Error:', error)
          streamingContent.value = ''
          messages.value.push({
            role: 'assistant',
            content: `连接错误：${error.message}`,
          })
          isGenerating.value = false
          abortController = null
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
      })
    }
    streamingContent.value = ''
    isGenerating.value = false
    abortController = null
  }

  function clearMessages() {
    messages.value = []
    currentConversationId.value = null
  }

  return {
    messages: readonly(messages),
    isGenerating: readonly(isGenerating),
    streamingContent: readonly(streamingContent),
    currentConversationId: readonly(currentConversationId),
    sendMessage,
    cancelGeneration,
    clearMessages,
  }
}
