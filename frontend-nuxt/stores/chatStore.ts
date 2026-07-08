import { defineStore } from 'pinia'

interface Message {
  id?: string
  role: 'user' | 'assistant' | 'system'
  content: string
  citations?: any[]
  agentTrace?: any[]
  createdAt?: string
}

interface Conversation {
  id: string
  title: string
  messageCount: number
  createdAt: string
  updatedAt: string
}

export const useChatStore = defineStore('chat', {
  state: () => ({
    conversations: [] as Conversation[],
    currentConversationId: null as string | null,
    messages: [] as Message[],
    isGenerating: false,
    streamingContent: '',
    // Agent 相关状态
    agentMode: false,
    agentMaxRetries: 2,
    agentEnableWebSearch: false,
    currentAgentThoughts: [] as any[],
    currentToolCalls: [] as any[],
  }),

  getters: {
    currentMessages: (state) => state.messages,
    conversationList: (state) => state.conversations,
    isAgentMode: (state) => state.agentMode,
  },

  actions: {
    setCurrentConversation(id: string | null) {
      this.currentConversationId = id
    },

    addMessage(msg: Message) {
      this.messages.push(msg)
    },

    clearMessages() {
      this.messages = []
      this.currentConversationId = null
    },

    setGenerating(val: boolean) {
      this.isGenerating = val
    },

    appendStreamingContent(text: string) {
      this.streamingContent += text
    },

    clearStreaming() {
      this.streamingContent = ''
    },

    setConversations(list: Conversation[]) {
      this.conversations = list
    },

    // Agent 相关 actions
    toggleAgentMode(enabled: boolean) {
      this.agentMode = enabled
    },

    setAgentMaxRetries(retries: number) {
      this.agentMaxRetries = retries
    },

    setAgentEnableWebSearch(enabled: boolean) {
      this.agentEnableWebSearch = enabled
    },

    addAgentThought(thought: any) {
      this.currentAgentThoughts.push(thought)
    },

    clearAgentThoughts() {
      this.currentAgentThoughts = []
    },

    addToolCall(tool: any) {
      this.currentToolCalls.push(tool)
    },

    clearToolCalls() {
      this.currentToolCalls = []
    },

    resetAgentState() {
      this.currentAgentThoughts = []
      this.currentToolCalls = []
    },
  },
})
