<template>
  <div class="thought">
    <button class="thought-head" @click="open = !open">
      <AppIcon name="agent" :size="14" />
      <span>Agent 思考过程 ({{ thoughts.length }})</span>
      <AppIcon name="chevron" :size="14" class="chev" :class="{ up: open }" />
    </button>
    <transition name="expand">
      <div v-if="open" class="thought-body">
        <div v-for="(t, i) in thoughts" :key="i" class="step">
          <div class="step-dot" />
          <div class="step-content">
            <div v-if="t.thought" class="step-thought">{{ t.thought }}</div>
            <div v-if="t.action" class="step-action">
              <span class="step-label">动作</span> {{ t.action }}
            </div>
            <div v-if="t.action_input" class="step-io">
              <span class="step-label">输入</span> {{ truncate(t.action_input) }}
            </div>
            <div v-if="t.action_output" class="step-io out">
              <span class="step-label">输出</span> {{ truncate(t.action_output) }}
            </div>
            <div v-if="t.step" class="step-name">{{ t.step }}</div>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'

defineProps<{ thoughts: any[] }>()
const open = ref(false)

function truncate(v: any): string {
  const s = typeof v === 'string' ? v : JSON.stringify(v)
  return s.length > 300 ? s.slice(0, 300) + '…' : s
}
</script>

<style scoped>
.thought {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}
.thought-head {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 9px 12px;
  background: transparent;
  border: none;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
}
.thought-head .chev {
  margin-left: auto;
  transition: transform 0.2s;
}
.thought-head .chev.up {
  transform: rotate(90deg);
}
.thought-body {
  padding: 4px 14px 12px;
}
.step {
  display: flex;
  gap: 10px;
  padding: 6px 0;
}
.step-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--primary-grad);
  margin-top: 5px;
  flex-shrink: 0;
  box-shadow: 0 0 0 3px var(--primary-grad-soft);
}
.step-content {
  flex: 1;
  font-size: 12.5px;
  line-height: 1.55;
}
.step-thought {
  color: var(--text);
}
.step-action {
  color: var(--primary-600);
  font-weight: 600;
  margin-top: 3px;
}
.step-io {
  color: var(--text-2);
  margin-top: 2px;
  word-break: break-word;
}
.step-io.out {
  color: var(--success);
}
.step-label {
  display: inline-block;
  font-size: 10.5px;
  font-weight: 700;
  color: var(--text-3);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  margin-right: 4px;
}
.step-name {
  font-weight: 600;
  color: var(--text);
}
.expand-enter-active,
.expand-leave-active {
  transition: all 0.2s ease;
  overflow: hidden;
}
.expand-enter-from,
.expand-leave-to {
  opacity: 0;
  max-height: 0;
}
.expand-enter-to,
.expand-leave-from {
  max-height: 800px;
}
</style>
