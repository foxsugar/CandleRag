<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>我的记忆</h1>
        <p class="page-sub">系统从对话中自动抽取关于你的事实与偏好，用于个性化回答。你可随时查看或删除。</p>
      </div>
      <button v-if="items.length" class="btn btn-ghost btn-sm danger" :disabled="loading" @click="onClear">
        清空全部
      </button>
    </div>

    <div v-if="loading" class="state">加载中…</div>
    <div v-else-if="!items.length" class="state empty">
      <AppIcon name="agent" :size="28" />
      <p>暂无记忆。继续对话，系统会自动学习你的偏好。</p>
    </div>
    <div v-else class="mem-list">
      <div v-for="m in items" :key="m.id" class="mem-card">
        <div class="mem-top">
          <span class="tag" :class="m.mem_type">{{ m.mem_type === 'fact' ? '事实' : '偏好' }}</span>
          <span v-if="m.mem_key" class="tag key">{{ m.mem_key }}</span>
          <span class="imp">重要度 {{ m.importance.toFixed(1) }}</span>
          <button class="del" @click="onDelete(m)">删除</button>
        </div>
        <div class="mem-content">{{ m.content }}</div>
        <div class="mem-meta">
          <span>命中 {{ m.hit_count }} 次</span>
          <span>{{ formatTime(m.created_at) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { memoryApi, type MemoryItem } from '@/api/memory'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const items = ref<MemoryItem[]>([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const res = await memoryApi.list()
    items.value = res.items
  } catch (e: any) {
    ui.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

function formatTime(t: string | null) {
  if (!t) return ''
  const d = new Date(t)
  return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

async function onDelete(m: MemoryItem) {
  if (!window.confirm('确定删除这条记忆？')) return
  try {
    await memoryApi.delete(m.id)
    items.value = items.value.filter((x) => x.id !== m.id)
    ui.success('已删除')
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}

async function onClear() {
  if (!window.confirm('确定清空全部记忆？此操作不可恢复。')) return
  try {
    await memoryApi.clear()
    items.value = []
    ui.success('已清空')
  } catch (e: any) {
    ui.error(e.message || '清空失败')
  }
}

onMounted(load)
</script>

<style scoped>
.page {
  max-width: 820px;
  margin: 0 auto;
}
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
  max-width: 560px;
}
.btn {
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  border-radius: 10px;
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.btn-sm {
  padding: 6px 12px;
  font-size: 12.5px;
}
.btn-ghost:hover {
  border-color: var(--primary);
  color: var(--primary-600);
}
.btn.danger:hover {
  border-color: var(--danger, #e5484d);
  color: var(--danger, #e5484d);
}
.state {
  padding: 48px 0;
  text-align: center;
  color: var(--text-3);
  font-size: 14px;
}
.state.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.mem-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.mem-card {
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 16px;
  background: var(--surface);
}
.mem-top {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
.tag {
  font-size: 11.5px;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 99px;
}
.tag.fact {
  background: var(--primary-grad-soft, #eef2ff);
  color: var(--primary-600, #4f46e5);
}
.tag.key {
  background: #f1f5f9;
  color: #475569;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.tag.preference {
  background: #ecfdf5;
  color: #059669;
}
.imp {
  font-size: 12px;
  color: var(--text-3);
}
.del {
  margin-left: auto;
  border: none;
  background: transparent;
  color: var(--text-3);
  font-size: 12.5px;
  cursor: pointer;
}
.del:hover {
  color: var(--danger, #e5484d);
}
.mem-content {
  font-size: 14px;
  color: var(--text);
  line-height: 1.5;
}
.mem-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 8px;
  font-size: 11.5px;
  color: var(--text-3);
}
</style>
