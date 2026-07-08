import { request } from './client'

export interface AgentConfig {
  id: string
  name: string
  description: string | null
  model_name: string
  temperature: number
  max_retries: number
  tools: string[]
  system_prompt: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export const agentApi = {
  listConfigs(skip = 0, limit = 100) {
    return request<{ items: AgentConfig[]; total: number }>(`/agent/configs?skip=${skip}&limit=${limit}`)
  },
  getConfig(id: string) {
    return request<AgentConfig>(`/agent/configs/${id}`)
  },
  createConfig(data: any) {
    return request<any>('/agent/configs', { method: 'POST', body: JSON.stringify(data) })
  },
  updateConfig(id: string, data: any) {
    return request<any>(`/agent/configs/${id}`, { method: 'PUT', body: JSON.stringify(data) })
  },
  deleteConfig(id: string) {
    return request<{ message: string }>(`/agent/configs/${id}`, { method: 'DELETE' })
  },
  listTraces(skip = 0, limit = 30) {
    return request<{ items: any[]; total: number }>(`/agent/traces?skip=${skip}&limit=${limit}`)
  },
  getTrace(messageId: string) {
    return request<any>(`/agent/traces/${messageId}`)
  },
}
