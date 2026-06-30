<template>
  <div class="page-container">
    <div class="flex-between mb-6">
      <h1 class="text-2xl font-bold">知识库管理</h1>
      <el-button type="primary" @click="showCreateDialog = true">
        <el-icon><Plus /></el-icon>
        创建知识库
      </el-button>
    </div>

    <el-table :data="knowledgeList" stripe v-loading="loading" class="w-full">
      <el-table-column prop="name" label="名称" min-width="150" />
      <el-table-column prop="description" label="描述" min-width="250" show-overflow-tooltip />
      <el-table-column prop="embedding_model" label="嵌入模型" width="200" />
      <el-table-column prop="document_count" label="文档数" width="100" />
      <el-table-column prop="chunk_count" label="切片数" width="100" />
      <el-table-column prop="created_at" label="创建时间" width="180" />
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button text type="primary" @click="router.push(`/knowledge/${row.id}`)">详情</el-button>
          <el-button text type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <KnowledgeCreateDialog v-model:visible="showCreateDialog" @created="fetchList" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import KnowledgeCreateDialog from '~/components/knowledge/KnowledgeCreateDialog.vue'

const router = useRouter()
const { knowledgeList, loading, fetchKnowledgeList, deleteKnowledge } = useKnowledge()
const showCreateDialog = ref(false)

onMounted(() => {
  fetchKnowledgeList()
})

async function handleDelete(row: any) {
  try {
    await ElMessageBox.confirm(`确定删除知识库 "${row.name}"？此操作不可撤销。`, '确认删除')
    await deleteKnowledge(row.id)
    ElMessage.success('知识库已删除')
    fetchKnowledgeList()
  } catch {
    // cancelled
  }
}

function useKnowledge() {
  const knowledgeList = ref<any[]>([])
  const loading = ref(false)

  async function fetchKnowledgeList() {
    loading.value = true
    try {
      const { public: { apiBase } } = useRuntimeConfig()
      const res = await fetch(`${apiBase}/knowledge`)
      const data = await res.json()
      knowledgeList.value = (data.items || []).map((kb: any) => ({
        ...kb,
        document_count: 0,
        chunk_count: 0,
      }))
    } catch (e) {
      console.error('Failed to fetch knowledge list:', e)
    } finally {
      loading.value = false
    }
  }

  async function deleteKnowledge(id: string) {
    const { public: { apiBase } } = useRuntimeConfig()
    await fetch(`${apiBase}/knowledge/${id}`, { method: 'DELETE' })
  }

  return { knowledgeList, loading, fetchKnowledgeList, deleteKnowledge }
}
</script>
