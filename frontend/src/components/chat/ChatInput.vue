<template>
  <div class="chat-input">
    <textarea
      ref="ta"
      class="ci-textarea"
      :placeholder="disabled ? '正在生成回答…' : '输入你的问题，Enter 发送，Shift+Enter 换行'"
      :disabled="disabled"
      v-model="text"
      rows="1"
      @input="autoGrow"
      @keydown.enter.exact.prevent="send"
    />
    <button class="ci-send" :disabled="disabled || !text.trim()" @click="send" title="发送">
      <AppIcon :name="disabled ? 'stop' : 'send'" :size="18" />
    </button>
  </div>
</template>

<script setup lang="ts">
import { nextTick, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'

const props = defineProps<{ disabled?: boolean }>()
const emit = defineEmits<{ (e: 'send', text: string): void; (e: 'stop'): void }>()

const text = ref('')
const ta = ref<HTMLTextAreaElement | null>(null)

function autoGrow() {
  const el = ta.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 160) + 'px'
}

function send() {
  if (props.disabled) {
    emit('stop')
    return
  }
  const v = text.value.trim()
  if (!v) return
  emit('send', v)
  text.value = ''
  nextTick(() => {
    if (ta.value) ta.value.style.height = 'auto'
  })
}
</script>

<style scoped>
.chat-input {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  background: var(--surface-2);
  border: 1px solid var(--border-strong);
  border-radius: 26px;
  padding: 8px 8px 8px 16px;
  box-shadow: var(--shadow-sm);
  transition: border-color 0.15s, box-shadow 0.15s;
}
.chat-input:focus-within {
  border-color: var(--text-3);
  box-shadow: 0 0 0 2px rgba(0, 0, 0, 0.06);
}
.ci-textarea {
  flex: 1;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.55;
  max-height: 160px;
  padding: 7px 0;
}
.ci-textarea:disabled {
  opacity: 0.6;
}
.ci-send {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: none;
  background: var(--solid-bg);
  color: var(--solid-fg);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: opacity 0.15s, transform 0.1s;
}
.ci-send:hover:not(:disabled) {
  opacity: 0.85;
}
.ci-send:hover:not(:disabled) {
  filter: brightness(1.07);
}
.ci-send:active:not(:disabled) {
  transform: scale(0.95);
}
.ci-send:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
