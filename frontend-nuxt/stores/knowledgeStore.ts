import { defineStore } from 'pinia'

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

export const useKnowledgeStore = defineStore('knowledge', {
  state: () => ({
    knowledgeBases: [] as KnowledgeBase[],
    currentKb: null as KnowledgeBase | null,
    loading: false,
  }),

  actions: {
    async fetchList() {
      this.loading = true
      try {
        const { public: { apiBase } } = useRuntimeConfig()
        const res = await fetch(`${apiBase}/knowledge`)
        const data = await res.json()
        this.knowledgeBases = data.items || []
      } catch (e) {
        console.error('Failed to fetch knowledge bases:', e)
      } finally {
        this.loading = false
      }
    },

    async fetchById(id: string) {
      try {
        const { public: { apiBase } } = useRuntimeConfig()
        const res = await fetch(`${apiBase}/knowledge/${id}`)
        if (res.ok) {
          this.currentKb = await res.json()
        }
      } catch (e) {
        console.error('Failed to fetch knowledge base:', e)
      }
    },

    async delete(id: string): Promise<boolean> {
      try {
        const { public: { apiBase } } = useRuntimeConfig()
        const res = await fetch(`${apiBase}/knowledge/${id}`, { method: 'DELETE' })
        if (res.ok) {
          this.knowledgeBases = this.knowledgeBases.filter(kb => kb.id !== id)
          return true
        }
      } catch (e) {
        console.error('Failed to delete knowledge base:', e)
      }
      return false
    },
  },
})
