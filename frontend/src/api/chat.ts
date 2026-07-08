import { request } from './client'

export interface Conversation {
  id: string
  title: string
  kb_id: string | null
  message_count: number
  token_count: number
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: any[]
  agent_trace: any[]
  tokens_input: number
  tokens_output: number
  latency_ms: number
  model_name: string
  created_at: string
}

export const chatApi = {
  listConversations(skip = 0, limit = 50) {
    return request<{ items: Conversation[]; total: number }>(
      `/chat/conversations?skip=${skip}&limit=${limit}`,
    )
  },
  getConversation(id: string) {
    return request<Conversation & { messages: ChatMessage[] }>(`/chat/conversations/${id}`)
  },
  deleteConversation(id: string) {
    return request<{ message: string }>(`/chat/conversations/${id}`, { method: 'DELETE' })
  },
}
