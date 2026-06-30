<template>
  <div class="page-container">
    <div class="mb-4">
      <el-button text @click="router.push('/knowledge')">
        <el-icon><ArrowLeft /></el-icon>
        返回知识库列表
      </el-button>
    </div>

    <div v-if="kb" class="mb-6">
      <h1 class="text-2xl font-bold mb-2">{{ kb.name }}</h1>
      <p class="text-gray-500 mb-4">{{ kb.description || '暂无描述' }}</p>
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="嵌入模型">{{ kb.embedding_model }}</el-descriptions-item>
        <el-descriptions-item label="向量维度">{{ kb.vector_dimension }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="kb.is_active ? 'success' : 'info'">
            {{ kb.is_active ? '活跃' : '停用' }}
          </el-tag>
        </el-descriptions-item>
      </el-descriptions>
    </div>

    <div class="flex-between mb-4">
      <h2 class="text-lg font-bold">文档列表</h2>
      <el-upload
        :action="uploadUrl"
        :headers="{ 'Content-Type': 'multipart/form-data' }"
        :show-file-list="false"
        :on-success="onUploadSuccess"
        :on-error="onUploadError"
        :data="{}"
        name="file"
      >
        <el-button type="primary">
          <el-icon><Upload /></el-icon>
          上传文档
        </el-button>
      </el-upload>
    </div>

    <el-table :data="documents" stripe v-loading="docLoading" class="w-full">
      <el-table-column prop="filename" label="文件名" min-width="200" />
      <el-table-column prop="file_type" label="类型" width="80" />
      <el-table-column prop="file_size" label="大小" width="100">
        <template #default="{ row }">
          {{ (row.file_size / 1024).toFixed(1) }} KB
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="120">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">
            {{ statusText(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="chunk_count" label="切片数" width="80" />
      <el-table-column prop="created_at" label="上传时间" width="180" />
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button text type="danger" @click="handleDeleteDoc(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { ArrowLeft, Upload } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'

const router = useRouter()
const route = useRoute()
const kbId = route.params.id as string

const { public: { apiBase } } = useRuntimeConfig()
const uploadUrl = computed(() => `${apiBase}/knowledge/${kbId}/documents`)

const kb = ref<any>(null)
const documents = ref<any[]>([])
const docLoading = ref(false)

function statusType(status: string) {
  const map: Record<string, string> = { pending: 'info', processing: 'warning', indexed: 'success', failed: 'danger' }
  return map[status] || 'info'
}

function statusText(status: string) {
  const map: Record<string, string> = { pending: '待处理', processing: '处理中', indexed: '已完成', failed: '失败' }
  return map[status] || status
}

onMounted(async () => {
  await Promise.all([fetchKnowledge(), fetchDocuments()])
})

async function fetchKnowledge() {
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`)
    kb.value = await res.json()
  } catch (e) {
    console.error('Failed to fetch knowledge base:', e)
  }
}

async function fetchDocuments() {
  docLoading.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}/documents`)
    const data = await res.json()
    documents.value = data.items || []
  } catch (e) {
    console.error('Failed to fetch documents:', e)
  } finally {
    docLoading.value = false
  }
}

function onUploadSuccess() {
  ElMessage.success('文档上传成功，正在处理中...')
  fetchDocuments()
}

function onUploadError() {
  ElMessage.error('文档上传失败')
}

async function handleDeleteDoc(row: any) {
  try {
    await ElMessageBox.confirm(`确定删除文档 "${row.filename}"？`, '确认删除')
    await fetch(`${apiBase}/documents/${row.id}`, { method: 'DELETE' })
    ElMessage.success('文档已删除')
    fetchDocuments()
  } catch {
    // cancelled
  }
}
</script>
