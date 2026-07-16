<template>
  <div class="hl-text">
    <template v-for="(seg, i) in segments" :key="i"><mark v-if="seg.hit">{{ seg.text }}</mark><template v-else>{{ seg.text }}</template></template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  content?: string
  highlights?: [number, number][]
}>()

const segments = computed(() => {
  const text = props.content || ''
  const raw = (props.highlights || []).slice().sort((a, b) => a[0] - b[0])
  // 合并重叠 / 相邻区间
  const merged: [number, number][] = []
  for (const [s, e] of raw) {
    if (merged.length && s <= merged[merged.length - 1][1]) {
      merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], e)
    } else {
      merged.push([s, e])
    }
  }
  const res: { text: string; hit: boolean }[] = []
  let cursor = 0
  for (const [s, e] of merged) {
    if (s > cursor) res.push({ text: text.slice(cursor, s), hit: false })
    if (e > s) res.push({ text: text.slice(s, e), hit: true })
    cursor = e
  }
  if (cursor < text.length) res.push({ text: text.slice(cursor), hit: false })
  return res
})
</script>

<style scoped>
.hl-text mark {
  background: color-mix(in srgb, var(--warning, #f5a623) 35%, transparent);
  color: inherit;
  border-radius: 3px;
  padding: 0 1px;
}
</style>
