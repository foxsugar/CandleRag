<template>
  <div class="citations">
    <div class="cit-head">
      <AppIcon name="link" :size="14" />
      <span>引用来源 ({{ citations.length }})</span>
    </div>
    <div class="cit-list">
      <div v-for="(c, i) in citations" :key="i" class="cit-item">
        <div class="cit-top">
          <span class="cit-doc">
            <AppIcon name="doc" :size="13" />
            {{ c.document || '未知文档' }}
          </span>
          <span v-if="c.page" class="cit-page">P{{ c.page }}</span>
          <span v-if="c.score != null" class="cit-score">相关度 {{ Math.round(c.score * 100) }}%</span>
        </div>
        <div class="cit-content">{{ c.content }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'

defineProps<{ citations: any[] }>()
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
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 8px 10px;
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
.cit-score {
  margin-left: auto;
  color: var(--success);
  font-weight: 600;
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
