<template>
  <div class="page-container">
    <!-- 顶部操作栏 -->
    <div class="flex-between mb-4">
      <el-button text @click="router.push('/knowledge')">
        <el-icon><ArrowLeft /></el-icon>
        返回知识库列表
      </el-button>
      <div class="flex items-center gap-2">
        <el-button @click="router.push(`/chat?kbId=${kbId}`)">
          <el-icon><ChatDotSquare /></el-icon>
          用此知识库对话
        </el-button>
        <!-- Phase 4: 导出整个知识库 -->
        <el-dropdown trigger="click" size="small">
          <el-button>
            导出知识库 <el-icon><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item @click="handleExportKb('txt')">导出 TXT</el-dropdown-item>
              <el-dropdown-item @click="handleExportKb('md')">导出 Markdown</el-dropdown-item>
              <el-dropdown-item @click="handleExportKb('pdf')">导出 PDF</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button @click="openEditDialog">
          <el-icon><Edit /></el-icon>
          编辑
        </el-button>
        <el-button
          v-if="kb"
          :type="kb.is_active ? 'warning' : 'success'"
          plain
          @click="toggleActive"
          :loading="togglingActive"
        >
          {{ kb.is_active ? '停用' : '启用' }}
        </el-button>
        <el-button type="danger" plain @click="handleDeleteKb">
          <el-icon><Delete /></el-icon>
          删除
        </el-button>
      </div>
    </div>

    <!-- 加载中 -->
    <div v-if="kbLoading" class="flex-center py-20">
      <el-icon class="is-loading text-3xl text-blue-500"><Loading /></el-icon>
    </div>

    <!-- 错误信息 -->
    <div v-else-if="kbError" class="card p-8 text-center">
      <div class="text-5xl mb-4 opacity-30">🔍</div>
      <p class="text-lg text-gray-500 mb-4">{{ kbError }}</p>
      <el-button @click="fetchKnowledge">重新加载</el-button>
    </div>

    <!-- 知识库详情 -->
    <template v-else-if="kb">
      <!-- 基本信息 -->
      <div class="card mb-6">
        <div class="p-6">
          <div class="flex items-start justify-between mb-4">
            <div class="flex-1">
              <div class="flex items-center gap-3 mb-2">
                <h1 class="text-2xl font-bold">{{ kb.name }}</h1>
                <el-tag :type="kb.is_active ? 'success' : 'info'" size="small">
                  {{ kb.is_active ? '活跃' : '已停用' }}
                </el-tag>
              </div>
              <p class="text-gray-500">{{ kb.description || '暂无描述' }}</p>
            </div>
          </div>

          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="嵌入模型">{{ kb.embedding_model }}</el-descriptions-item>
            <el-descriptions-item label="向量维度">{{ kb.vector_dimension || '-' }}</el-descriptions-item>
            <el-descriptions-item label="Chroma 集合">{{ kb.chroma_collection }}</el-descriptions-item>
            <el-descriptions-item label="切片大小">
              {{ kb.chunk_strategy?.chunk_size ?? '-' }} 字符
            </el-descriptions-item>
            <el-descriptions-item label="重叠大小">
              {{ kb.chunk_strategy?.chunk_overlap ?? '-' }} 字符
            </el-descriptions-item>
            <el-descriptions-item label="分隔符">
              <span v-if="kb.chunk_strategy?.separators?.length">
                <el-tag
                  v-for="sep in kb.chunk_strategy.separators"
                  :key="sep"
                  size="small"
                  class="mr-1"
                >
                  {{ sep === '\n\n' ? '双换行' : sep === '\n' ? '单换行' : sep }}
                </el-tag>
              </span>
              <span v-else>-</span>
            </el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(kb.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(kb.updated_at) }}</el-descriptions-item>
          </el-descriptions>
        </div>
      </div>

      <!-- 统计卡片 -->
      <el-row :gutter="16" class="mb-6">
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon bg-blue-50 text-blue-500">
              <el-icon :size="22"><Document /></el-icon>
            </div>
            <div>
              <div class="text-2xl font-bold">{{ docTotal }}</div>
              <div class="text-sm text-gray-400">文档总数</div>
            </div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon bg-purple-50 text-purple-500">
              <el-icon :size="22"><Grid /></el-icon>
            </div>
            <div>
              <div class="text-2xl font-bold">{{ totalChunks }}</div>
              <div class="text-sm text-gray-400">切片总数</div>
            </div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon bg-green-50 text-green-500">
              <el-icon :size="22"><DataBoard /></el-icon>
            </div>
            <div>
              <div class="text-2xl font-bold">{{ totalSizeStr }}</div>
              <div class="text-sm text-gray-400">总文件大小</div>
            </div>
          </div>
        </el-col>
        <!-- Phase 4: 标注统计 -->
        <el-col :span="6">
          <div class="stat-card cursor-pointer" @click="activeTab = 'annotations'">
            <div class="stat-icon bg-orange-50 text-orange-500">
              <el-icon :size="22"><EditPen /></el-icon>
            </div>
            <div>
              <div class="text-2xl font-bold">{{ annotationStats.total_annotations }}</div>
              <div class="text-sm text-gray-400">标注数</div>
            </div>
          </div>
        </el-col>
      </el-row>

      <!-- Phase 4: Tab 切换 -->
      <el-tabs v-model="activeTab" class="mb-4">
        <el-tab-pane label="文档管理" name="documents">
          <!-- 文档管理内容 -->
          <div class="card">
            <div class="flex-between px-6 py-4 border-b border-gray-100">
              <div class="flex items-center gap-4">
                <h2 class="text-lg font-bold">文档列表</h2>
                <span class="text-sm text-gray-400">共 {{ docTotal }} 个文档</span>
              </div>
              <div class="flex items-center gap-3">
                <el-button
                  :icon="Refresh"
                  circle
                  @click="fetchDocuments"
                  :loading="docLoading"
                  title="刷新"
                />
                <el-upload
                  :action="uploadUrl"
                  :show-file-list="false"
                  :on-success="onUploadSuccess"
                  :on-error="onUploadError"
                  name="file"
                  :accept="allowedExtensions"
                >
                  <el-button type="primary">
                    <el-icon><Upload /></el-icon>
                    上传文档
                  </el-button>
                </el-upload>
              </div>
            </div>

            <div class="px-6 py-2 bg-gray-50 text-xs text-gray-400 flex items-center gap-1">
              <el-icon :size="14"><InfoFilled /></el-icon>
              支持格式：{{ allowedExtensionsDisplay }}
            </div>

            <el-table
              :data="documents"
              stripe
              v-loading="docLoading"
              class="w-full"
              empty-text="暂无文档，请上传文档到该知识库"
            >
              <el-table-column label="文件名" min-width="220">
                <template #default="{ row }">
                  <div class="flex items-center gap-2">
                    <el-icon :size="16" :color="fileTypeColor(row.file_type)">
                      <component :is="fileTypeIcon(row.file_type)" />
                    </el-icon>
                    <span class="truncate" :title="row.filename">{{ row.filename }}</span>
                  </div>
                </template>
              </el-table-column>
              <el-table-column prop="file_type" label="类型" width="80" align="center">
                <template #default="{ row }">
                  <el-tag size="small" effect="plain">{{ row.file_type?.toUpperCase() }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="大小" width="100" align="right">
                <template #default="{ row }">
                  {{ formatFileSize(row.file_size) }}
                </template>
              </el-table-column>
              <el-table-column label="状态" width="130" align="center">
                <template #default="{ row }">
                  <div class="flex items-center justify-center gap-1">
                    <el-icon v-if="row.status === 'processing'" class="is-loading" :size="14" color="#e6a23c">
                      <Loading />
                    </el-icon>
                    <el-tag :type="statusType(row.status)" size="small">
                      {{ statusText(row.status) }}
                    </el-tag>
                  </div>
                  <div
                    v-if="row.status === 'failed' && row.error_message"
                    class="text-xs text-red-400 mt-1 truncate max-w-[120px]"
                    :title="row.error_message"
                  >
                    {{ row.error_message }}
                  </div>
                </template>
              </el-table-column>
              <el-table-column prop="chunk_count" label="切片数" width="80" align="center" />
              <el-table-column prop="created_at" label="上传时间" width="170">
                <template #default="{ row }">
                  {{ formatTime(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column label="操作" width="180" fixed="right" align="center">
                <template #default="{ row }">
                  <el-dropdown trigger="click" size="small">
                    <el-button text type="primary" size="small">
                      操作 <el-icon><ArrowDown /></el-icon>
                    </el-button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item
                          v-if="row.status === 'failed'"
                          @click="handleReindex(row)"
                        >
                          重试
                        </el-dropdown-item>
                        <el-dropdown-item
                          v-if="row.status === 'indexed' || row.status === 'completed'"
                          @click="handleExportDoc(row, 'txt')"
                        >
                          导出 TXT
                        </el-dropdown-item>
                        <el-dropdown-item
                          v-if="row.status === 'indexed' || row.status === 'completed'"
                          @click="handleExportDoc(row, 'md')"
                        >
                          导出 Markdown
                        </el-dropdown-item>
                        <el-dropdown-item
                          v-if="row.status === 'indexed' || row.status === 'completed'"
                          @click="handleExportDoc(row, 'pdf')"
                        >
                          导出 PDF
                        </el-dropdown-item>
                        <el-dropdown-item divided @click="handleDeleteDoc(row)">
                          <span class="text-red-500">删除</span>
                        </el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </template>
              </el-table-column>
            </el-table>

            <div v-if="docTotal > 0" class="flex-center px-6 py-3 border-t border-gray-100">
              <el-pagination
                v-model:current-page="docPage"
                v-model:page-size="docPageSize"
                :total="docTotal"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                small
                @current-change="() => fetchDocuments()"
                @size-change="() => fetchDocuments()"
              />
            </div>
          </div>
        </el-tab-pane>

        <!-- Phase 4: 知识库测试与标注 -->
        <el-tab-pane label="测试与标注" name="annotations">
          <div class="card">
            <div class="flex-between px-6 py-4 border-b border-gray-100">
              <h2 class="text-lg font-bold">
                标注列表
                <span class="text-sm text-gray-400 ml-2">共 {{ annotationStats.total_annotations }} 条</span>
              </h2>
              <el-button type="primary" size="small" @click="showAnnotationDialog = true">
                <el-icon><Plus /></el-icon>
                新建标注
              </el-button>
            </div>

            <!-- 标注统计概览 -->
            <div class="px-6 py-3 bg-gray-50 flex gap-6 text-sm">
              <span>已审批: <b class="text-green-600">{{ annotationStats.approved_count }}</b></span>
              <span>待审批: <b class="text-orange-500">{{ annotationStats.pending_count }}</b></span>
              <span>平均相关度: <b class="text-blue-600">{{ annotationStats.average_relevance_score }}</b></span>
            </div>

            <el-table
              :data="annotations"
              stripe
              v-loading="annotationLoading"
              class="w-full"
              empty-text="暂无标注，点击「新建标注」创建测试问题"
            >
              <el-table-column label="问题" min-width="200">
                <template #default="{ row }">
                  <span class="truncate block max-w-[200px]" :title="row.question">{{ row.question }}</span>
                </template>
              </el-table-column>
              <el-table-column label="期望答案" min-width="150" show-overflow-tooltip>
                <template #default="{ row }">
                  {{ row.expected_answer || '-' }}
                </template>
              </el-table-column>
              <el-table-column label="实际答案" min-width="150" show-overflow-tooltip>
                <template #default="{ row }">
                  {{ row.actual_answer || '-' }}
                </template>
              </el-table-column>
              <el-table-column label="相关度" width="80" align="center">
                <template #default="{ row }">
                  <el-rate v-if="row.relevance_score" :model-value="row.relevance_score" :max="5" disabled size="small" />
                  <span v-else class="text-gray-400">-</span>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="90" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.is_approved === true ? 'success' : row.is_approved === false ? 'danger' : 'warning'" size="small">
                    {{ row.is_approved === true ? '通过' : row.is_approved === false ? '驳回' : '待审' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="创建时间" width="170">
                <template #default="{ row }">
                  {{ formatTime(row.created_at) }}
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120" align="center">
                <template #default="{ row }">
                  <el-button text type="primary" size="small" @click="openAnnotationEdit(row)">编辑</el-button>
                  <el-button text type="danger" size="small" @click="handleDeleteAnnotation(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-tab-pane>
      </el-tabs>
    </template>

    <!-- 编辑知识库对话框 -->
    <el-dialog
      v-model="editDialogVisible"
      title="编辑知识库"
      width="500px"
      destroy-on-close
    >
      <el-form ref="editFormRef" :model="editForm" :rules="editRules" label-width="100px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="editForm.name" placeholder="知识库名称" maxlength="200" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="editForm.description"
            type="textarea"
            :rows="3"
            placeholder="知识库描述（可选）"
          />
        </el-form-item>
        <el-form-item label="切片大小">
          <el-input-number v-model="editForm.chunk_size" :min="128" :max="2048" :step="128" />
          <span class="ml-2 text-xs text-gray-400">字符</span>
        </el-form-item>
        <el-form-item label="重叠大小">
          <el-input-number v-model="editForm.chunk_overlap" :min="0" :max="512" :step="32" />
          <span class="ml-2 text-xs text-gray-400">字符</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSubmitting" @click="handleEditSubmit">
          保存
        </el-button>
      </template>
    </el-dialog>

    <!-- Phase 4: 新建/编辑标注对话框 -->
    <el-dialog
      v-model="showAnnotationDialog"
      :title="annotationEditMode ? '编辑标注' : '新建标注'"
      width="500px"
      destroy-on-close
      @close="annotationEditMode = false; annotationEditId = null"
    >
      <el-form label-width="100px">
        <el-form-item label="测试问题">
          <el-input
            v-model="annotationForm.question"
            type="textarea"
            :rows="3"
            placeholder="输入要测试的问题"
            maxlength="1000"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="期望答案（可选）">
          <el-input
            v-model="annotationForm.expected_answer"
            type="textarea"
            :rows="4"
            placeholder="预期的理想答案"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAnnotationDialog = false">取消</el-button>
        <el-button type="primary" :loading="annotationSubmitting" @click="handleCreateAnnotation">
          {{ annotationEditMode ? '保存' : '创建' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  ArrowLeft, Upload, Delete, Edit, Document, Grid, DataBoard,
  ChatDotSquare, Loading, Refresh, InfoFilled, Files, ArrowDown, EditPen, Plus,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'

const router = useRouter()
const route = useRoute()
const kbId = route.params.id as string

const { public: { apiBase } } = useRuntimeConfig()
const uploadUrl = computed(() => `${apiBase}/knowledge/${kbId}/documents`)

const allowedExtensions = '.pdf,.docx,.doc,.txt,.md,.csv,.png,.jpg,.jpeg,.webp,.bmp'
const allowedExtensionsDisplay = 'PDF, DOCX, DOC, TXT, MD, CSV, PNG, JPG, JPEG, WEBP, BMP'

// ---------- 知识库状态 ----------
const kb = ref<any>(null)
const kbLoading = ref(true)
const kbError = ref<string | null>(null)

// ---------- 文档状态 ----------
const documents = ref<any[]>([])
const docLoading = ref(false)
const docPage = ref(1)
const docPageSize = ref(20)
const docTotal = ref(0)
const reindexingId = ref<string | null>(null)

// ---------- Tab 状态 ----------
const activeTab = ref('documents')

// ---------- 标注状态 (Phase 4) ----------
const annotations = ref<any[]>([])
const annotationLoading = ref(false)
const showAnnotationDialog = ref(false)
const annotationStats = ref({
  total_annotations: 0,
  approved_count: 0,
  pending_count: 0,
  average_relevance_score: 0,
})

// 标注表单
const annotationForm = ref({
  question: '',
  expected_answer: '',
})
const annotationEditMode = ref(false)
const annotationEditId = ref<string | null>(null)
const annotationSubmitting = ref(false)

// 统计计算
const totalChunks = computed(() =>
  documents.value.reduce((sum, doc) => sum + (doc.chunk_count || 0), 0)
)
const totalSize = computed(() =>
  documents.value.reduce((sum, doc) => sum + (doc.file_size || 0), 0)
)
const totalSizeStr = computed(() => formatFileSize(totalSize.value))

// 编辑知识库
const editDialogVisible = ref(false)
const editFormRef = ref()
const editSubmitting = ref(false)
const togglingActive = ref(false)

const editForm = ref({
  name: '',
  description: '',
  chunk_size: 512,
  chunk_overlap: 128,
})

const editRules = {
  name: [{ required: true, message: '请输入知识库名称', trigger: 'blur' }],
}

// 自动刷新
let autoRefreshTimer: ReturnType<typeof setInterval> | null = null
const hasProcessingDocs = computed(() =>
  documents.value.some(d => d.status === 'pending' || d.status === 'processing')
)

// ---------- 生命周期 ----------
onMounted(async () => {
  await fetchKnowledge()
  await fetchDocuments()
  await fetchAnnotations()
  await fetchAnnotationStats()
})

onUnmounted(() => {
  stopAutoRefresh()
})

// ---------- 自动刷新 ----------
function startAutoRefresh() {
  if (autoRefreshTimer) return
  autoRefreshTimer = setInterval(() => {
    if (hasProcessingDocs.value) {
      fetchDocuments()
    } else {
      stopAutoRefresh()
    }
  }, 3000)
}

function stopAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer)
    autoRefreshTimer = null
  }
}

// ---------- 获取知识库 ----------
async function fetchKnowledge() {
  kbLoading.value = true
  kbError.value = null
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`)
    if (!res.ok) {
      if (res.status === 404) throw new Error('知识库不存在或已被删除')
      throw new Error(`加载失败 (${res.status})`)
    }
    kb.value = await res.json()
  } catch (e: any) {
    kbError.value = e.message || '加载知识库失败'
  } finally {
    kbLoading.value = false
  }
}

// ---------- 获取文档列表 ----------
async function fetchDocuments(resetPage = false) {
  if (resetPage) docPage.value = 1
  docLoading.value = true
  try {
    const params = new URLSearchParams({
      skip: String((docPage.value - 1) * docPageSize.value),
      limit: String(docPageSize.value),
    })
    const res = await fetch(`${apiBase}/knowledge/${kbId}/documents?${params}`)
    const data = await res.json()
    documents.value = data.items || []
    docTotal.value = data.total || 0

    if (hasProcessingDocs.value) {
      startAutoRefresh()
    } else {
      stopAutoRefresh()
    }
  } catch (e) {
    console.error('Failed to fetch documents:', e)
  } finally {
    docLoading.value = false
  }
}

// ---------- 上传回调 ----------
function onUploadSuccess() {
  ElMessage.success('文档上传成功，正在处理中...')
  docPage.value = 1
  fetchDocuments()
}

function onUploadError(err: any) {
  const msg = err?.message || err?.toString() || '未知错误'
  ElMessage.error(`文档上传失败: ${msg}`)
}

// ---------- 删除知识库 ----------
async function handleDeleteKb() {
  try {
    await ElMessageBox.confirm(
      `确定删除知识库「${kb.value?.name}」？此操作会同时删除该知识库下的所有文档和向量数据，且不可撤销。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
    await fetch(`${apiBase}/knowledge/${kbId}`, { method: 'DELETE' })
    ElMessage.success('知识库已删除')
    router.push('/knowledge')
  } catch {
    // cancelled
  }
}

// ---------- 切换活跃状态 ----------
async function toggleActive() {
  togglingActive.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: !kb.value.is_active }),
    })
    if (!res.ok) throw new Error('操作失败')
    kb.value = await res.json()
    ElMessage.success(kb.value.is_active ? '知识库已启用' : '知识库已停用')
  } catch (e: any) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    togglingActive.value = false
  }
}

// ---------- 编辑知识库 ----------
function openEditDialog() {
  editForm.value = {
    name: kb.value.name || '',
    description: kb.value.description || '',
    chunk_size: kb.value.chunk_strategy?.chunk_size ?? 512,
    chunk_overlap: kb.value.chunk_strategy?.chunk_overlap ?? 128,
  }
  editDialogVisible.value = true
}

async function handleEditSubmit() {
  const valid = await editFormRef.value?.validate().catch(() => false)
  if (!valid) return

  editSubmitting.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: editForm.value.name,
        description: editForm.value.description || null,
        chunk_strategy: {
          chunk_size: editForm.value.chunk_size,
          chunk_overlap: editForm.value.chunk_overlap,
          separators: kb.value.chunk_strategy?.separators || ['\n\n', '\n', '。', '！', '？'],
        },
      }),
    })
    if (!res.ok) throw new Error('更新失败')
    kb.value = await res.json()
    ElMessage.success('知识库已更新')
    editDialogVisible.value = false
  } catch (e: any) {
    ElMessage.error(e.message || '更新失败')
  } finally {
    editSubmitting.value = false
  }
}

// ---------- 删除文档 ----------
async function handleDeleteDoc(row: any) {
  try {
    await ElMessageBox.confirm(`确定删除文档「${row.filename}」？`, '确认删除')
    const res = await fetch(`${apiBase}/documents/${row.id}`, { method: 'DELETE' })
    if (!res.ok) throw new Error('删除失败')
    ElMessage.success('文档已删除')
    fetchDocuments(true)
  } catch {
    // cancelled
  }
}

// ---------- 重新索引 ----------
async function handleReindex(row: any) {
  reindexingId.value = row.id
  try {
    const res = await fetch(`${apiBase}/documents/${row.id}/reindex`, { method: 'POST' })
    if (!res.ok) throw new Error('重试失败')
    ElMessage.success('已重新触发处理')
    fetchDocuments()
  } catch (e: any) {
    ElMessage.error(e.message || '重试失败')
  } finally {
    reindexingId.value = null
  }
}

// ---------- 文档导出 (Phase 4) ----------
async function handleExportDoc(row: any, format: string) {
  try {
    const url = `${apiBase}/documents/${row.id}/export?format=${format}`
    window.open(url, '_blank')
  } catch (e: any) {
    ElMessage.error(`导出失败: ${e.message}`)
  }
}

async function handleExportKb(format: string) {
  try {
    const url = `${apiBase}/knowledge/${kbId}/export?format=${format}`
    window.open(url, '_blank')
  } catch (e: any) {
    ElMessage.error(`导出失败: ${e.message}`)
  }
}

// ---------- 标注操作 (Phase 4) ----------
async function fetchAnnotations() {
  annotationLoading.value = true
  try {
    const params = new URLSearchParams({ kb_id: kbId, limit: '50' })
    const res = await fetch(`${apiBase}/annotations?${params}`)
    const data = await res.json()
    annotations.value = data.items || []
  } catch (e) {
    console.error('Failed to fetch annotations:', e)
  } finally {
    annotationLoading.value = false
  }
}

async function fetchAnnotationStats() {
  try {
    const res = await fetch(`${apiBase}/annotations/stats/${kbId}`)
    const data = await res.json()
    annotationStats.value = {
      total_annotations: data.total_annotations || 0,
      approved_count: data.approved_count || 0,
      pending_count: data.pending_count || 0,
      average_relevance_score: data.average_relevance_score || 0,
    }
  } catch {
    // ignore
  }
}

async function handleCreateAnnotation() {
  if (!annotationForm.value.question.trim()) {
    ElMessage.warning('请输入问题')
    return
  }
  annotationSubmitting.value = true
  try {
    const res = await fetch(`${apiBase}/annotations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kb_id: kbId,
        question: annotationForm.value.question,
        expected_answer: annotationForm.value.expected_answer || null,
      }),
    })
    if (!res.ok) throw new Error('创建标注失败')
    ElMessage.success('标注创建成功')
    showAnnotationDialog.value = false
    annotationForm.value = { question: '', expected_answer: '' }
    await fetchAnnotations()
    await fetchAnnotationStats()
  } catch (e: any) {
    ElMessage.error(e.message || '创建标注失败')
  } finally {
    annotationSubmitting.value = false
  }
}

function openAnnotationEdit(row: any) {
  annotationEditMode.value = true
  annotationEditId.value = row.id
  annotationForm.value = {
    question: row.question,
    expected_answer: row.expected_answer || '',
  }
  showAnnotationDialog.value = true
}

async function handleDeleteAnnotation(row: any) {
  try {
    await ElMessageBox.confirm('确定删除该标注？', '确认删除')
    const res = await fetch(`${apiBase}/annotations/${row.id}`, { method: 'DELETE' })
    if (!res.ok) throw new Error('删除失败')
    ElMessage.success('标注已删除')
    await fetchAnnotations()
    await fetchAnnotationStats()
  } catch {
    // cancelled
  }
}

// ---------- 工具函数 ----------
function statusType(status: string): 'info' | 'warning' | 'success' | 'danger' {
  const map: Record<string, 'info' | 'warning' | 'success' | 'danger'> = {
    pending: 'info',
    processing: 'warning',
    indexed: 'success',
    completed: 'success',
    failed: 'danger',
  }
  return map[status] || 'info'
}

function statusText(status: string): string {
  const map: Record<string, string> = {
    pending: '待处理',
    processing: '处理中',
    indexed: '已完成',
    completed: '已完成',
    failed: '失败',
  }
  return map[status] || status
}

function formatTime(t: string | null): string {
  if (!t) return '-'
  return dayjs(t).format('YYYY-MM-DD HH:mm')
}

function formatFileSize(bytes: number): string {
  if (!bytes || bytes === 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function fileTypeIcon(fileType: string) {
  const map: Record<string, any> = {
    pdf: Files,
    docx: Document,
    doc: Document,
    txt: Files,
    md: Files,
    csv: Files,
  }
  return map[fileType?.toLowerCase()] || Files
}

function fileTypeColor(fileType: string): string {
  const map: Record<string, string> = {
    pdf: '#e74c3c',
    docx: '#2b7cd3',
    doc: '#2b7cd3',
    txt: '#7f8c8d',
    md: '#4a90d9',
    csv: '#27ae60',
  }
  return map[fileType?.toLowerCase()] || '#909399'
}

// ---------- 生命周期 ----------
onMounted(async () => {
  await fetchKnowledge()
  await fetchDocuments()
})

onUnmounted(() => {
  stopAutoRefresh()
})

// ---------- 自动刷新 ----------
function startAutoRefresh() {
  if (autoRefreshTimer) return
  autoRefreshTimer = setInterval(() => {
    if (hasProcessingDocs.value) {
      fetchDocuments()
    } else {
      stopAutoRefresh()
    }
  }, 3000)
}

function stopAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer)
    autoRefreshTimer = null
  }
}

// ---------- 获取知识库 ----------
async function fetchKnowledge() {
  kbLoading.value = true
  kbError.value = null
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`)
    if (!res.ok) {
      if (res.status === 404) throw new Error('知识库不存在或已被删除')
      throw new Error(`加载失败 (${res.status})`)
    }
    kb.value = await res.json()
  } catch (e: any) {
    kbError.value = e.message || '加载知识库失败'
  } finally {
    kbLoading.value = false
  }
}

// ---------- 获取文档列表 ----------
async function fetchDocuments(resetPage = false) {
  if (resetPage) docPage.value = 1
  docLoading.value = true
  try {
    const params = new URLSearchParams({
      skip: String((docPage.value - 1) * docPageSize.value),
      limit: String(docPageSize.value),
    })
    const res = await fetch(`${apiBase}/knowledge/${kbId}/documents?${params}`)
    const data = await res.json()
    documents.value = data.items || []
    docTotal.value = data.total || 0

    // 如果有处理中的文档，启动自动刷新
    if (hasProcessingDocs.value) {
      startAutoRefresh()
    } else {
      stopAutoRefresh()
    }
  } catch (e) {
    console.error('Failed to fetch documents:', e)
  } finally {
    docLoading.value = false
  }
}

// ---------- 上传回调 ----------
function onUploadSuccess() {
  ElMessage.success('文档上传成功，正在处理中...')
  docPage.value = 1
  fetchDocuments()
}

function onUploadError(err: any) {
  const msg = err?.message || err?.toString() || '未知错误'
  ElMessage.error(`文档上传失败: ${msg}`)
}

// ---------- 删除知识库 ----------
async function handleDeleteKb() {
  try {
    await ElMessageBox.confirm(
      `确定删除知识库「${kb.value?.name}」？此操作会同时删除该知识库下的所有文档和向量数据，且不可撤销。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
    await fetch(`${apiBase}/knowledge/${kbId}`, { method: 'DELETE' })
    ElMessage.success('知识库已删除')
    router.push('/knowledge')
  } catch {
    // cancelled
  }
}

// ---------- 切换活跃状态 ----------
async function toggleActive() {
  togglingActive.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: !kb.value.is_active }),
    })
    if (!res.ok) throw new Error('操作失败')
    kb.value = await res.json()
    ElMessage.success(kb.value.is_active ? '知识库已启用' : '知识库已停用')
  } catch (e: any) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    togglingActive.value = false
  }
}

// ---------- 编辑知识库 ----------
function openEditDialog() {
  editForm.value = {
    name: kb.value.name || '',
    description: kb.value.description || '',
    chunk_size: kb.value.chunk_strategy?.chunk_size ?? 512,
    chunk_overlap: kb.value.chunk_strategy?.chunk_overlap ?? 128,
  }
  editDialogVisible.value = true
}

async function handleEditSubmit() {
  const valid = await editFormRef.value?.validate().catch(() => false)
  if (!valid) return

  editSubmitting.value = true
  try {
    const res = await fetch(`${apiBase}/knowledge/${kbId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: editForm.value.name,
        description: editForm.value.description || null,
        chunk_strategy: {
          chunk_size: editForm.value.chunk_size,
          chunk_overlap: editForm.value.chunk_overlap,
          separators: kb.value.chunk_strategy?.separators || ['\n\n', '\n', '。', '！', '？'],
        },
      }),
    })
    if (!res.ok) throw new Error('更新失败')
    kb.value = await res.json()
    ElMessage.success('知识库已更新')
    editDialogVisible.value = false
  } catch (e: any) {
    ElMessage.error(e.message || '更新失败')
  } finally {
    editSubmitting.value = false
  }
}

// ---------- 删除文档 ----------
async function handleDeleteDoc(row: any) {
  try {
    await ElMessageBox.confirm(`确定删除文档「${row.filename}」？`, '确认删除')
    const res = await fetch(`${apiBase}/documents/${row.id}`, { method: 'DELETE' })
    if (!res.ok) throw new Error('删除失败')
    ElMessage.success('文档已删除')
    fetchDocuments(true)
  } catch {
    // cancelled
  }
}

// ---------- 重新索引 ----------
async function handleReindex(row: any) {
  reindexingId.value = row.id
  try {
    const res = await fetch(`${apiBase}/documents/${row.id}/reindex`, { method: 'POST' })
    if (!res.ok) throw new Error('重试失败')
    ElMessage.success('已重新触发处理')
    fetchDocuments()
  } catch (e: any) {
    ElMessage.error(e.message || '重试失败')
  } finally {
    reindexingId.value = null
  }
}

// ---------- 文档导出 (Phase 4) ----------
async function handleExportDoc(row: any, format: string) {
  try {
    const url = `${apiBase}/documents/${row.id}/export?format=${format}`
    window.open(url, '_blank')
  } catch (e: any) {
    ElMessage.error(`导出失败: ${e.message}`)
  }
}

// ---------- 工具函数 ----------
function statusType(status: string): 'info' | 'warning' | 'success' | 'danger' {
  const map: Record<string, 'info' | 'warning' | 'success' | 'danger'> = {
    pending: 'info',
    processing: 'warning',
    indexed: 'success',
    completed: 'success',
    failed: 'danger',
  }
  return map[status] || 'info'
}

function statusText(status: string): string {
  const map: Record<string, string> = {
    pending: '待处理',
    processing: '处理中',
    indexed: '已完成',
    completed: '已完成',
    failed: '失败',
  }
  return map[status] || status
}

function formatTime(t: string | null): string {
  if (!t) return '-'
  return dayjs(t).format('YYYY-MM-DD HH:mm')
}

function formatFileSize(bytes: number): string {
  if (!bytes || bytes === 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function fileTypeIcon(fileType: string) {
  const map: Record<string, any> = {
    pdf: Files,
    docx: Document,
    doc: Document,
    txt: Files,
    md: Files,
    csv: Files,
  }
  return map[fileType?.toLowerCase()] || Files
}

function fileTypeColor(fileType: string): string {
  const map: Record<string, string> = {
    pdf: '#e74c3c',
    docx: '#2b7cd3',
    doc: '#2b7cd3',
    txt: '#7f8c8d',
    md: '#4a90d9',
    csv: '#27ae60',
  }
  return map[fileType?.toLowerCase()] || '#909399'
}
</script>

<style scoped>
.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid #f0f0f0;
  transition: box-shadow 0.2s;
}
.stat-card:hover {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
</style>
