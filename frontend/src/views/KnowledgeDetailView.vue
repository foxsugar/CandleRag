<template>
  <div class="page" v-if="kb">
    <div class="page-head">
      <div class="head-left">
        <button class="btn btn-icon btn-ghost" @click="router.back()">
          <AppIcon name="chevron" :size="18" style="transform: rotate(180deg)" />
        </button>
        <div>
          <h1>{{ kb.name }}</h1>
          <p class="page-sub">{{ kb.description || '暂无描述' }} · {{ kb.embedding_model }}</p>
        </div>
      </div>
      <div class="head-actions">
        <button class="btn" @click="exportKb">
          <AppIcon name="download" :size="15" /> 导出知识库
        </button>
        <button class="btn btn-primary" @click="fileInput?.click()">
          <AppIcon name="upload" :size="15" /> 上传文档
        </button>
        <input ref="fileInput" type="file" multiple hidden accept=".pdf,.docx,.doc,.txt,.md,.csv,.png,.jpg,.jpeg,.webp,.bmp" @change="onFiles" />
      </div>
    </div>

    <div
      class="dropzone"
      :class="{ over: dragOver }"
      @dragover.prevent="dragOver = true"
      @dragleave.prevent="dragOver = false"
      @drop.prevent="onDrop"
      @click="fileInput?.click()"
    >
      <AppIcon name="upload" :size="22" />
      <span>拖拽文件到此处，或<span class="dz-link">点击选择</span></span>
      <small>支持 PDF / Word / TXT / MD / CSV / 图片</small>
    </div>

    <div class="doc-panel card">
      <div class="doc-head">
        <h3>文档列表 ({{ docs.length }})</h3>
        <button class="btn btn-ghost btn-sm" @click="loadDocs" :disabled="loading">
          <AppIcon name="refresh" :size="14" /> 刷新
        </button>
      </div>

      <div v-if="loading" class="doc-rows">
        <div v-for="n in 3" :key="n" class="skeleton doc-row" style="height: 56px" />
      </div>
      <div v-else-if="!docs.length" class="doc-empty">
        <AppIcon name="doc" :size="26" />
        <p>还没有文档，上传试试吧</p>
      </div>
      <div v-else class="doc-rows">
        <div v-for="d in docs" :key="d.id" class="doc-row">
          <div class="doc-ico"><AppIcon name="doc" :size="18" /></div>
          <div class="doc-info">
            <div class="doc-name">{{ d.filename }}</div>
            <div class="doc-sub">
              {{ fileSize(d.file_size) }} · {{ d.chunk_count }} 切片
              <span v-if="d.error_message" class="doc-err"> · {{ d.error_message }}</span>
            </div>
          </div>
          <span class="badge" :class="statusClass(d.status)">{{ statusText(d.status) }}</span>
          <div class="doc-ops">
            <button class="icon-btn" @click="reindex(d)" title="重新索引" :disabled="d.status === 'processing'">
              <AppIcon name="refresh" :size="15" />
            </button>
            <a class="icon-btn" :href="documentApi.exportUrl(d.id, 'md')" target="_blank" title="导出">
              <AppIcon name="download" :size="15" />
            </a>
            <button class="icon-btn danger" @click="removeDoc(d)" title="删除">
              <AppIcon name="trash" :size="15" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
  <div v-else class="loading-center"><span class="spin"><AppIcon name="agent" :size="22" /></span></div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import { knowledgeApi, type KnowledgeBase } from '@/api/knowledge'
import { documentApi, type DocumentItem, type DocStatus } from '@/api/document'
import { fileSize } from '@/utils/format'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const router = useRouter()
const ui = useUiStore()

const kbId = route.params.id as string
const kb = ref<KnowledgeBase | null>(null)
const docs = ref<DocumentItem[]>([])
const loading = ref(true)
const dragOver = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
let pollTimer: number | null = null
let pollCount = 0
const MAX_POLL_COUNT = 120 // 最多轮询 120 次 × 3秒 = 6 分钟

const statusMap: Record<DocStatus, { text: string; cls: string }> = {
  pending: { text: '等待中', cls: 'badge-warning' },
  processing: { text: '处理中', cls: 'badge-info' },
  indexed: { text: '已索引', cls: 'badge-success' },
  completed: { text: '已完成', cls: 'badge-success' },
  failed: { text: '失败', cls: 'badge-danger' },
}
function statusText(s: DocStatus) {
  return statusMap[s]?.text || s
}
function statusClass(s: DocStatus) {
  return statusMap[s]?.cls || 'badge'
}

async function loadKb() {
  try {
    kb.value = await knowledgeApi.get(kbId)
  } catch (e: any) {
    ui.error(e.message || '加载知识库失败')
  }
}

async function loadDocs() {
  loading.value = true
  try {
    const data = await documentApi.list(kbId)
    docs.value = data.items || []
  } catch (e: any) {
    ui.error(e.message || '加载文档失败')
  } finally {
    loading.value = false
  }
}

function startPolling() {
  stopPolling()
  pollCount = 0
  pollTimer = window.setInterval(async () => {
    pollCount++
    if (pollCount >= MAX_POLL_COUNT) {
      console.warn(`[KnowledgeDetail] 轮询已达上限 (${MAX_POLL_COUNT} 次)，文档可能处理异常，请手动刷新`)
      stopPolling()
      return
    }
    if (docs.value.some((d) => d.status === 'processing' || d.status === 'pending')) {
      await loadDocs()
    } else {
      stopPolling()
    }
  }, 3000)
}
function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  pollCount = 0
}

async function uploadFiles(files: FileList | File[]) {
  const arr = Array.from(files)
  if (!arr.length) return
  for (const f of arr) {
    try {
      await documentApi.upload(kbId, f)
    } catch (e: any) {
      ui.error(`上传 ${f.name} 失败：${e.message}`)
    }
  }
  ui.success(`已上传 ${arr.length} 个文件，正在后台处理`)
  await loadDocs()
  startPolling()
}

function onFiles(e: Event) {
  const target = e.target as HTMLInputElement
  if (target.files) uploadFiles(target.files)
  target.value = ''
}
function onDrop(e: DragEvent) {
  dragOver.value = false
  if (e.dataTransfer?.files) uploadFiles(e.dataTransfer.files)
}

async function reindex(d: DocumentItem) {
  try {
    await documentApi.reindex(d.id)
    ui.info('已触发重新索引')
    await loadDocs()
    startPolling()
  } catch (e: any) {
    ui.error(e.message || '操作失败')
  }
}

async function removeDoc(d: DocumentItem) {
  if (!confirm(`删除文档「${d.filename}」？`)) return
  try {
    await documentApi.remove(d.id)
    ui.success('已删除')
    await loadDocs()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}

function exportKb() {
  window.open(documentApi.exportKbUrl(kbId, 'md'), '_blank')
}

onMounted(async () => {
  await Promise.all([loadKb(), loadDocs()])
})
onUnmounted(stopPolling)
</script>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
  flex-wrap: wrap;
}
.head-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.head-left h1 {
  font-size: 22px;
}
.page-sub {
  color: var(--text-2);
  margin: 2px 0 0;
  font-size: 13px;
}
.head-actions {
  display: flex;
  gap: 10px;
}
.dropzone {
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--radius);
  padding: 22px;
  text-align: center;
  color: var(--text-2);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  transition: all 0.18s;
  margin-bottom: 16px;
  background: var(--surface-2);
}
.dropzone:hover,
.dropzone.over {
  border-color: var(--primary);
  background: var(--primary-grad-soft);
  color: var(--primary-600);
}
.dz-link {
  color: var(--primary-600);
  font-weight: 600;
}
.dropzone small {
  color: var(--text-3);
  font-size: 11.5px;
}
.doc-panel {
  padding: 16px 18px;
}
.doc-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.doc-head h3 {
  font-size: 15px;
}
.doc-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.doc-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: 12px;
  transition: background 0.15s;
}
.doc-row:hover {
  background: var(--surface-2);
}
.doc-ico {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--primary-grad-soft);
  color: var(--primary-600);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.doc-info {
  flex: 1;
  min-width: 0;
}
.doc-name {
  font-weight: 600;
  font-size: 13.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.doc-sub {
  font-size: 11.5px;
  color: var(--text-3);
}
.doc-err {
  color: var(--danger);
}
.doc-ops {
  display: flex;
  gap: 6px;
}
.icon-btn {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  text-decoration: none;
}
.icon-btn:hover:not(:disabled) {
  color: var(--primary-600);
  border-color: var(--primary);
}
.icon-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.icon-btn.danger:hover {
  color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 40%, transparent);
  background: color-mix(in srgb, var(--danger) 10%, transparent);
}
.doc-empty {
  text-align: center;
  color: var(--text-3);
  padding: 36px 0;
}
.doc-empty p {
  margin-top: 8px;
  font-size: 13px;
}
.loading-center {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 60vh;
  color: var(--primary);
}
</style>
