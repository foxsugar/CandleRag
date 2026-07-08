import { request } from './client'

export type DocStatus = 'pending' | 'processing' | 'indexed' | 'completed' | 'failed'

export interface DocumentItem {
  id: string
  kb_id: string
  filename: string
  file_type: string
  file_size: number
  status: DocStatus
  error_message: string | null
  chunk_count: number
  page_count: number
  created_at: string
  updated_at: string
}

export const documentApi = {
  upload(kbId: string, file: File) {
    const form = new FormData()
    form.append('file', file)
    return request<DocumentItem>(`/knowledge/${kbId}/documents`, { method: 'POST', body: form })
  },
  list(kbId: string, skip = 0, limit = 100) {
    return request<{ items: DocumentItem[]; total: number }>(
      `/knowledge/${kbId}/documents?skip=${skip}&limit=${limit}`,
    )
  },
  get(kbId: string, docId: string) {
    return request<DocumentItem>(`/knowledge/${kbId}/documents/${docId}`)
  },
  remove(docId: string) {
    return request<{ message: string }>(`/documents/${docId}`, { method: 'DELETE' })
  },
  reindex(docId: string) {
    return request<{ message: string }>(`/documents/${docId}/reindex`, { method: 'POST' })
  },
  exportUrl(docId: string, format = 'md') {
    return `/api/v1/documents/${docId}/export?format=${format}`
  },
  exportKbUrl(kbId: string, format = 'md') {
    return `/api/v1/knowledge/${kbId}/export?format=${format}`
  },
}
