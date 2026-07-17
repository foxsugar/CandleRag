import { request } from './client'

export interface ChunkStrategy {
  type?: string
  chunk_size?: number
  chunk_overlap?: number
  separators?: string[]
  parent_size?: number
  child_size?: number
  child_overlap?: number
  semantic_breakpoint_threshold?: number
}

export interface KnowledgeBase {
  id: string
  name: string
  description: string
  embedding_model: string
  chunk_strategy: ChunkStrategy | null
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
  create(data: { name: string; description?: string; embedding_model?: string; chunk_strategy?: ChunkStrategy }) {
    return request<KnowledgeBase>('/knowledge', { method: 'POST', body: JSON.stringify(data) })
  },
  update(id: string, data: Partial<{ name: string; description: string; is_active: boolean }>) {
    return request<KnowledgeBase>(`/knowledge/${id}`, { method: 'PUT', body: JSON.stringify(data) })
  },
  remove(id: string) {
    return request<{ message: string }>(`/knowledge/${id}`, { method: 'DELETE' })
  },
  // P2-10: 从网页 URL 抓取正文并入库
  ingestUrl(id: string, url: string) {
    return request<{ document_id: string; kb_id: string; filename: string; status: string }>(
      `/knowledge/${id}/ingest-url`,
      { method: 'POST', body: JSON.stringify({ url }) },
    )
  },
}

// ── P2-9 KB 协作 / 权限 / 分享 ──
export interface KBMember {
  id: string
  kb_id: string
  user_id: string
  role: string
  username?: string
  display_name?: string
  created_at: string
  updated_at: string
}

export interface KBShare {
  id: string
  kb_id: string
  token: string
  permission: string
  created_by: string
  created_at: string
  expires_at?: string | null
}

export const KB_ROLES = ['viewer', 'editor', 'admin', 'owner'] as const
export const KB_ROLE_LABEL: Record<string, string> = {
  viewer: '只读',
  editor: '可编辑',
  admin: '管理员',
  owner: '拥有者',
}

export const kbCollabApi = {
  listMembers(kbId: string) {
    return request<KBMember[]>(`/knowledge/${kbId}/members`)
  },
  addMember(kbId: string, userId: string, role: string) {
    return request<KBMember>(`/knowledge/${kbId}/members`, {
      method: 'POST',
      body: JSON.stringify({ user_id: userId, role }),
    })
  },
  updateMember(kbId: string, userId: string, role: string) {
    return request<KBMember>(`/knowledge/${kbId}/members/${userId}`, {
      method: 'PUT',
      body: JSON.stringify({ role }),
    })
  },
  removeMember(kbId: string, userId: string) {
    return request<{ message: string }>(`/knowledge/${kbId}/members/${userId}`, {
      method: 'DELETE',
    })
  },
  listShares(kbId: string) {
    return request<KBShare[]>(`/knowledge/${kbId}/shares`)
  },
  createShare(kbId: string, permission: string, expiresAt?: string) {
    return request<KBShare>(`/knowledge/${kbId}/shares`, {
      method: 'POST',
      body: JSON.stringify({ permission, expires_at: expiresAt }),
    })
  },
  revokeShare(kbId: string, shareId: string) {
    return request<{ message: string }>(`/knowledge/${kbId}/shares/${shareId}`, {
      method: 'DELETE',
    })
  },
}
