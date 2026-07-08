<template>
  <div class="feedback">
    <span class="fb-label">这条回答有帮助吗？</span>
    <button class="fb-btn" :class="{ active: rating === 1 }" @click="submit(1)" title="有帮助">
      <AppIcon name="check" :size="15" />
    </button>
    <button class="fb-btn down" :class="{ active: rating === 0 }" @click="submit(0)" title="没帮助">
      <AppIcon name="warning" :size="15" />
    </button>
    <span v-if="submitted" class="fb-done">已反馈</span>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { feedbackApi } from '@/api/feedback'
import { useUiStore } from '@/stores/ui'

const props = defineProps<{ messageId: string }>()
const ui = useUiStore()
const rating = ref<number | null>(null)
const submitted = ref(false)

async function submit(r: number) {
  rating.value = r
  try {
    await feedbackApi.create({ message_id: props.messageId, rating: r })
    submitted.value = true
    ui.success('感谢你的反馈')
  } catch (e: any) {
    ui.error(e.message || '反馈失败')
  }
}
</script>

<style scoped>
.feedback {
  display: flex;
  align-items: center;
  gap: 7px;
}
.fb-label {
  font-size: 12px;
  color: var(--text-3);
}
.fb-btn {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.fb-btn:hover {
  border-color: var(--success);
  color: var(--success);
}
.fb-btn.down:hover {
  border-color: var(--danger);
  color: var(--danger);
}
.fb-btn.active {
  background: color-mix(in srgb, var(--success) 14%, transparent);
  border-color: var(--success);
  color: var(--success);
}
.fb-btn.down.active {
  background: color-mix(in srgb, var(--danger) 14%, transparent);
  border-color: var(--danger);
  color: var(--danger);
}
.fb-done {
  font-size: 11.5px;
  color: var(--success);
  font-weight: 600;
}
</style>
