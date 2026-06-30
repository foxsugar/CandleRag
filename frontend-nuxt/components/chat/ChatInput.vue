<template>
  <div class="chat-input">
    <el-input
      ref="inputRef"
      v-model="inputText"
      type="textarea"
      :rows="3"
      :disabled="disabled"
      placeholder="输入你的问题... (Enter 发送，Shift+Enter 换行)"
      @keydown.enter.exact="handleSend"
      @keydown.shift.enter="handleShiftEnter"
      resize="none"
    />
    <div class="flex justify-between items-center mt-2">
      <div class="text-xs text-gray-400">
        {{ inputText.length }} / 10000
      </div>
      <el-button
        type="primary"
        :disabled="!inputText.trim() || disabled"
        :loading="disabled"
        @click="handleSend"
      >
        <el-icon><Promotion /></el-icon>
        发送
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Promotion } from '@element-plus/icons-vue'

const props = defineProps<{
  disabled?: boolean
}>()

const emit = defineEmits<{
  send: [text: string]
}>()

const inputRef = ref()
const inputText = ref('')

function handleSend() {
  const text = inputText.value.trim()
  if (!text || props.disabled) return
  emit('send', text)
  inputText.value = ''
}

function handleShiftEnter(e: Event) {
  // 允许 Shift+Enter 换行（默认行为）
}
</script>
