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
      <el-table-column label="文档数" width="100" align="center">
        <template #default="{ row }">
          {{ row.document_count ?? '-' }}
        </template>
      </el-table-column>
      <el-table-column label="切片数" width="100" align="center">
        <template #default="{ row }">
          {{ row.chunk_count ?? '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="180">
        <template #default="{ row }">
          {{ formatTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200">
        <template #default="{ row }">
          <NuxtLink :to="`/knowledge/${row.id}`" class="text-blue-500 text-sm no-underline">
            详情
          </NuxtLink>
          <el-button text type="danger" size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <KnowledgeCreateDialog v-model:visible="showCreateDialog" @created="fetchKnowledgeList" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'
import KnowledgeCreateDialog from '~/components/knowledge/KnowledgeCreateDialog.vue'

const { public: { apiBase } } = useRuntimeConfig()

const knowledgeList = ref<any[]>([])
const loading = ref(false)
const showCreateDialog = ref(false)

onMounted(() => {
  fetchKnowledgeList()
})

function formatTime(t: string | null): string {
  if (!t) return '-'
  return dayjs(t).format('YYYY-MM-DD HH:mm')
}

async function fetchKnowledgeList() {
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge`)
    const data = await res.json()
    knowledgeList.value = data.items || []
  } catch (e) {
    console.error('Failed to fetch knowledge list:', e)
  } finally {
    loading.value = false
  }
}

async function handleDelete(row: any) {
  try {
    await ElMessageBox.confirm(`确定删除知识库 "${row.name}"？此操作不可撤销。`, '确认删除')
    await fetch(`${apiBase}/knowledge/${row.id}`, { method: 'DELETE' })
    ElMessage.success('知识库已删除')
    fetchKnowledgeList()
  } catch {
    // cancelled
  }
}
</script>
