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
  // 文档原始文件地址，供查看器深链预览（PDF 支持 #page=N 跳转）
  fileUrl(docId: string) {
    return `/api/v1/documents/${docId}/file`
  },
  // 切片完整内容（查看器"加载完整片段"），q 用于高亮
  chunkFull(docId: string, chunkId: string, q?: string) {
    const qs = q ? `?q=${encodeURIComponent(q)}` : ''
    return request<{
      content: string
      highlights: [number, number][]
      page: number | null
      document_id: string
      chunk_id: string
    }>(`/documents/${docId}/chunks/${chunkId}${qs}`)
  },
}
