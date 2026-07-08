export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  citations?: Citation[]
  agentTrace?: AgentThought[]
  tokensInput?: number
  tokensOutput?: number
  latencyMs?: number
  modelName?: string
  createdAt: string
}

export interface Citation {
  chunkId: string
  content: string
  document: string
  page?: number
  score: number
}

export interface AgentThought {
  step: string
  thought: string
  action?: string
  actionInput?: string
  actionOutput?: string
}

export interface AgentConfig {
  enabled: boolean
  maxRetries?: number
  tools?: string[]
  enableWebSearch?: boolean
}

export interface Conversation {
  id: string
  title: string
  kbId?: string
  messageCount: number
  tokenCount: number
  createdAt: string
  updatedAt: string
}

export interface ChatRequest {
  conversationId?: string
  kbId?: string
  message: string
  model?: string
  temperature?: number
  stream?: boolean
  agentConfig?: AgentConfig
}

export interface SSEEvent {
  event: 'thinking' | 'tool_call' | 'chunk' | 'done' | 'error'
  data: string
}

export interface AgentConfigItem {
  id: string
  name: string
  description?: string
  modelName: string
  temperature: number
  maxRetries: number
  tools: string[]
  systemPrompt?: string
  isActive: boolean
  createdAt: string
  updatedAt: string
}
