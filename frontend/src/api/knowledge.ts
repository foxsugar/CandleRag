import { request } from './client'

export interface KnowledgeBase {
  id: string
  name: string
  description: string
  embedding_model: string
  chunk_strategy: string
  chroma_collection: string
  vector_dimension: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export const knowledgeApi = {
  list(skip = 0, limit = 100) {
    return request<{ items: KnowledgeBase[]; total: number }>(`/knowledge?skip=${skip}&limit=${limit}`)
  },
  get(id: string) {
    return request<KnowledgeBase>(`/knowledge/${id}`)
  },
  create(data: { name: string; description?: string; embedding_model?: string; chunk_strategy?: string }) {
    return request<KnowledgeBase>('/knowledge', { method: 'POST', body: JSON.stringify(data) })
  },
  update(id: string, data: Partial<{ name: string; description: string; is_active: boolean }>) {
    return request<KnowledgeBase>(`/knowledge/${id}`, { method: 'PUT', body: JSON.stringify(data) })
  },
  remove(id: string) {
    return request<{ message: string }>(`/knowledge/${id}`, { method: 'DELETE' })
  },
}
