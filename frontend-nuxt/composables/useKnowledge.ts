import { ref, readonly } from 'vue'

interface KnowledgeBase {
  id: string
  name: string
  description: string | null
  embedding_model: string
  chroma_collection: string
  vector_dimension: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export function useKnowledge() {
  const knowledgeList = ref<KnowledgeBase[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function fetchKnowledgeList() {
    loading.value = true
    error.value = null
    try {
      const { public: { apiBase } } = useRuntimeConfig()
      const res = await fetch(`${apiBase}/knowledge`)
      const data = await res.json()
      knowledgeList.value = data.items || []
    } catch (e: any) {
      error.value = e.message || '加载知识库列表失败'
      console.error('Failed to fetch knowledge list:', e)
    } finally {
      loading.value = false
    }
  }

  async function getKnowledge(id: string): Promise<KnowledgeBase | null> {
    try {
      const { public: { apiBase } } = useRuntimeConfig()
      const res = await fetch(`${apiBase}/knowledge/${id}`)
      if (!res.ok) return null
      return await res.json()
    } catch {
      return null
    }
  }

  async function createKnowledge(data: {
    name: string
    description?: string
    embedding_model?: string
    chunk_strategy?: any
  }): Promise<KnowledgeBase | null> {
    try {
      const { public: { apiBase } } = useRuntimeConfig()
      const res = await fetch(`${apiBase}/knowledge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      if (!res.ok) throw new Error('创建失败')
      const kb = await res.json()
      await fetchKnowledgeList()
      return kb
    } catch (e: any) {
      error.value = e.message
      return null
    }
  }

  async function deleteKnowledge(id: string): Promise<boolean> {
    try {
      const { public: { apiBase } } = useRuntimeConfig()
      const res = await fetch(`${apiBase}/knowledge/${id}`, { method: 'DELETE' })
      if (!res.ok) throw new Error('删除失败')
      await fetchKnowledgeList()
      return true
    } catch (e: any) {
      error.value = e.message
      return false
    }
  }

  return {
    knowledgeList: readonly(knowledgeList),
    loading: readonly(loading),
    error: readonly(error),
    fetchKnowledgeList,
    getKnowledge,
    createKnowledge,
    deleteKnowledge,
  }
}
