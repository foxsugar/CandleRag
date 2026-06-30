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
  }),

  getters: {
    currentMessages: (state) => state.messages,
    conversationList: (state) => state.conversations,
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
  },
})
