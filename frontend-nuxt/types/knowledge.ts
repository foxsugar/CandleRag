export interface ChunkStrategy {
  chunkSize: number
  chunkOverlap: number
  separators: string[]
}

export interface KnowledgeBase {
  id: string
  name: string
  description: string | null
  embeddingModel: string
  chunkStrategy: ChunkStrategy | null
  chromaCollection: string
  vectorDimension: number
  isActive: boolean
  createdAt: string
  updatedAt: string
}

export interface KnowledgeCreateRequest {
  name: string
  description?: string
  embeddingModel?: string
  chunkStrategy?: Partial<ChunkStrategy>
}

export interface KnowledgeUpdateRequest {
  name?: string
  description?: string
  chunkStrategy?: Partial<ChunkStrategy>
  isActive?: boolean
}

export interface Document {
  id: string
  kbId: string
  filename: string
  fileType: string
  fileSize: number
  status: 'pending' | 'processing' | 'indexed' | 'failed'
  errorMessage?: string
  chunkCount: number
  pageCount?: number
  createdAt: string
  updatedAt: string
}
