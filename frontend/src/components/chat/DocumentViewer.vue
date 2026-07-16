<template>
  <div class="viewer-overlay" @click.self="close">
    <div class="viewer-modal">
      <div class="viewer-head">
        <div class="viewer-title">
          <AppIcon name="doc" :size="15" />
          <span class="viewer-name">{{ filename }}</span>
          <span v-if="page && page > 0" class="viewer-page">第 {{ page }} 页</span>
          <span v-else-if="!isPdf && !isImage" class="viewer-page">整篇</span>
        </div>
        <button class="viewer-close" @click="close" title="关闭">
          <AppIcon name="close" :size="16" />
        </button>
      </div>

      <div class="viewer-body" :class="bodyClass">
        <!-- PDF：原生查看器跳页 + 下方附命中原文 -->
        <template v-if="isPdf">
          <iframe :src="iframeSrc" class="viewer-frame" frameborder="0" />
          <section v-if="displayContent" class="viewer-text viewer-text-below">
            <header class="viewer-text-head">
              <span class="viewer-text-label">命中原文<span v-if="page && page > 0"> · 第 {{ page }} 页</span></span>
              <button v-if="canLoadFull" class="viewer-loadmore" :disabled="loading" @click="loadFull">
                {{ loading ? '加载中…' : '加载完整片段' }}
              </button>
            </header>
            <HighlightText :content="displayContent" :highlights="displayHighlights" class="viewer-text-content" />
          </section>
        </template>

        <!-- 图片类：内嵌显示 -->
        <img v-else-if="isImage" :src="fileUrl" class="viewer-image" alt="预览" />

        <!-- 文本类（txt/md/csv/doc/docx 等）：直接展示命中片段 -->
        <section v-else-if="displayContent" class="viewer-text">
          <header class="viewer-text-head">
            <span class="viewer-text-label">命中原文</span>
            <button v-if="canLoadFull" class="viewer-loadmore" :disabled="loading" @click="loadFull">
              {{ loading ? '加载中…' : '加载完整片段' }}
            </button>
          </header>
          <HighlightText :content="displayContent" :highlights="displayHighlights" class="viewer-text-content" />
        </section>

        <div v-else class="viewer-empty">暂无可预览的文本内容</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import HighlightText from './HighlightText.vue'
import { documentApi } from '@/api/document'

const props = defineProps<{
  docId: string
  page?: number | null
  fileType?: string
  filename?: string
  content?: string
  highlights?: [number, number][]
  chunkId?: string
  query?: string
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const fileUrl = computed(() => documentApi.fileUrl(props.docId))
const ft = computed(() => (props.fileType || '').toLowerCase())
const isPdf = computed(() => ft.value === 'pdf')
const isImage = computed(() =>
  ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'gif'].includes(ft.value),
)
const iframeSrc = computed(() => {
  const base = fileUrl.value
  if (isPdf.value && props.page && props.page > 0) return `${base}#page=${props.page}`
  return base
})
const bodyClass = computed(() => ({
  'mode-pdf': isPdf.value,
  'mode-image': isImage.value,
  'mode-text': !isPdf.value && !isImage.value,
}))

// 展示内容（可被"加载完整片段"替换）
const displayContent = ref(props.content || '')
const displayHighlights = ref<[number, number][]>(props.highlights || [])
const loading = ref(false)
const canLoadFull = computed(
  () => !!props.chunkId && displayContent.value.length >= 280,
)

async function loadFull() {
  if (!props.chunkId || loading.value) return
  loading.value = true
  try {
    const res = await documentApi.chunkFull(props.docId, props.chunkId, props.query)
    displayContent.value = res.content
    displayHighlights.value = res.highlights || []
  } catch (e) {
    console.error('加载完整片段失败', e)
  } finally {
    loading.value = false
  }
}

function close() {
  emit('close')
}
</script>

<style scoped>
.viewer-overlay {
  position: fixed;
  inset: 0;
  background: rgba(8, 11, 20, 0.55);
  z-index: 80;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
  animation: fade 0.15s ease both;
}
.viewer-modal {
  width: min(1000px, 94vw);
  height: min(86vh, 900px);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: var(--shadow-lg);
}
.viewer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-2);
}
.viewer-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.viewer-name {
  font-size: 13.5px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 520px;
}
.viewer-page {
  font-size: 11.5px;
  color: var(--text-3);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 1px 7px;
}
.viewer-close {
  border: none;
  background: transparent;
  color: var(--text-2);
  cursor: pointer;
  padding: 6px;
  border-radius: 8px;
  display: inline-flex;
}
.viewer-close:hover {
  background: var(--surface-hover);
  color: var(--text);
}
.viewer-body {
  flex: 1;
  min-height: 0;
  background: #525659;
  display: flex;
  overflow: hidden;
}
.viewer-body.mode-pdf {
  flex-direction: column;
}
.viewer-body.mode-image {
  display: flex;
}
.viewer-frame {
  width: 100%;
  flex: 1;
  min-height: 0;
  border: none;
}
.viewer-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  margin: auto;
}
.viewer-text {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--surface);
}
.viewer-text-below {
  max-height: 38%;
  border-top: 1px solid var(--border);
}
.viewer-text-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-2);
}
.viewer-text-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
}
.viewer-loadmore {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--primary-600);
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 7px;
  cursor: pointer;
}
.viewer-loadmore:hover:not(:disabled) {
  border-color: var(--primary-600);
}
.viewer-loadmore:disabled {
  opacity: 0.6;
  cursor: default;
}
.viewer-text-content {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px 20px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13.5px;
  line-height: 1.75;
  color: var(--text);
  font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
}
.viewer-empty {
  color: var(--text-3);
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}
@keyframes fade {
  from { opacity: 0; }
  to { opacity: 1; }
}
</style>
