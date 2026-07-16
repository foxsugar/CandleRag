<template>
  <div class="citations">
    <div class="cit-head">
      <AppIcon name="link" :size="14" />
      <span>引用来源 ({{ citations.length }})</span>
    </div>
    <div class="cit-list">
      <button
        v-for="(c, i) in citations"
        :key="i"
        class="cit-item"
        :disabled="!c.document_id"
        :title="c.document_id ? '点击在文档中查看' : '缺少文档信息'"
        @click="onOpen(c)"
      >
        <div class="cit-top">
          <span class="cit-doc">
            <AppIcon name="doc" :size="13" />
            {{ c.document || '未知文档' }}
          </span>
          <span v-if="c.page != null && c.page > 0" class="cit-page">P{{ c.page }}</span>
          <span v-else class="cit-page cit-page-all">整篇</span>
          <span
            v-if="c.source_level && c.source_level !== 'unknown'"
            class="cit-badge"
            :class="'lvl-' + c.source_level"
          >{{ sourceLabel(c.source_level) }}</span>
          <span v-if="c.score != null" class="cit-score">相关度 {{ Math.round(c.score * 100) }}%</span>
        </div>
        <HighlightText :content="c.content" :highlights="c.highlights" class="cit-content" />
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'
import HighlightText from './HighlightText.vue'

const props = defineProps<{ citations: any[] }>()
const emit = defineEmits<{ (e: 'open', citation: any): void }>()

function sourceLabel(level: string): string {
  return { rule: '规则解析', ocr: 'OCR识别', vlm: '视觉模型' }[level] || level
}

function onOpen(c: any) {
  if (!c.document_id) return
  emit('open', c)
}
</script>

<style scoped>
.citations {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 10px 12px;
}
.cit-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
  margin-bottom: 8px;
}
.cit-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.cit-item {
  text-align: left;
  width: 100%;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 8px 10px;
  cursor: pointer;
  transition: all 0.15s;
  font: inherit;
  color: inherit;
}
.cit-item:hover:not(:disabled) {
  border-color: var(--primary-600);
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.06);
  transform: translateY(-1px);
}
.cit-item:disabled {
  cursor: default;
  opacity: 0.7;
}
.cit-top {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  flex-wrap: wrap;
}
.cit-doc {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--primary-600);
}
.cit-page,
.cit-score {
  font-size: 11px;
  color: var(--text-3);
}
.cit-page {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 1px 6px;
}
.cit-score {
  margin-left: auto;
  color: var(--success);
  font-weight: 600;
}
.cit-badge {
  font-size: 10.5px;
  font-weight: 600;
  border-radius: 6px;
  padding: 1px 6px;
  border: 1px solid transparent;
}
.lvl-rule {
  color: var(--info, #2f80ed);
  background: color-mix(in srgb, var(--info, #2f80ed) 12%, transparent);
  border-color: color-mix(in srgb, var(--info, #2f80ed) 30%, transparent);
}
.lvl-ocr {
  color: #b7791f;
  background: rgba(183, 121, 31, 0.12);
  border-color: rgba(183, 121, 31, 0.3);
}
.lvl-vlm {
  color: #9b51e0;
  background: rgba(155, 81, 224, 0.12);
  border-color: rgba(155, 81, 224, 0.3);
}
.cit-content {
  font-size: 12.5px;
  color: var(--text-2);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
