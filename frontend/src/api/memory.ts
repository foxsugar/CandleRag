import { request } from './client'

export interface MemoryItem {
  id: string
  mem_type: 'fact' | 'preference'
  mem_key: string | null
  content: string
  importance: number
  source: string
  hit_count: number
  created_at: string | null
  updated_at: string | null
}

export const memoryApi = {
  list: () => request<{ items: MemoryItem[]; total: number }>('/memory/'),
  delete: (id: string) => request(`/memory/${id}`, { method: 'DELETE' }),
  clear: () => request('/memory/clear', { method: 'DELETE' }),
}
