<template>
  <div class="chat-window flex flex-col h-full">
    <!-- 消息区域 -->
    <div ref="messageListRef" class="flex-1 overflow-y-auto px-4 py-6">
      <div v-if="messages.length === 0" class="flex-center h-full text-gray-400">
        <div class="text-center">
          <div class="text-5xl mb-4 opacity-30">💬</div>
          <p class="text-lg mb-2">开始你的对话</p>
          <p class="text-sm">在下方输入问题，开始与 AI 助手交流</p>
        </div>
      </div>

      <div v-for="(msg, index) in messages" :key="index" class="mb-6">
        <MessageBubble
          :role="msg.role"
          :content="msg.content"
          :citations="msg.citations"
          :agent-thoughts="msg.agentThoughts"
        />
      </div>

      <!-- 正在生成的指示 -->
      <div v-if="isGenerating" class="mb-6">
        <MessageBubble role="assistant" :content="streamingContent" :is-streaming="true" />
      </div>
    </div>

    <!-- 输入区域 -->
    <div class="border-t border-gray-200 p-4 bg-white">
      <!-- 知识库选择 -->
      <div class="flex items-center gap-2 mb-3">
        <el-select
          v-model="selectedKbId"
          placeholder="选择知识库（可选）"
          clearable
          size="small"
          style="width: 220px"
        >
          <el-option
            v-for="kb in knowledgeBases"
            :key="kb.id"
            :label="kb.name"
            :value="kb.id"
          />
        </el-select>
        <span v-if="isGenerating" class="text-xs text-orange-500 flex items-center gap-1">
          <el-icon class="is-loading"><Loading /></el-icon>
          AI 正在生成...
        </span>
      </div>

      <ChatInput
        :disabled="isGenerating"
        @send="handleSend"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { Loading } from '@element-plus/icons-vue'
import MessageBubble from '~/components/chat/MessageBubble.vue'
import ChatInput from '~/components/chat/ChatInput.vue'
import { useChat } from '~/composables/useChat'

const { messages, isGenerating, streamingContent, sendMessage } = useChat()

const messageListRef = ref<HTMLElement | null>(null)
const selectedKbId = ref<string | undefined>(undefined)
const knowledgeBases = ref<any[]>([])

// 加载知识库列表
onMounted(async () => {
  try {
    const { public: { apiBase } } = useRuntimeConfig()
    const res = await fetch(`${apiBase}/knowledge`)
    const data = await res.json()
    knowledgeBases.value = data.items || []
  } catch {
    console.warn('Failed to load knowledge bases')
  }

  // 加载对话列表
  await loadConversations()
})

// 滚动到底部
watch(
  [messages, streamingContent],
  () => {
    nextTick(() => {
      if (messageListRef.value) {
        messageListRef.value.scrollTop = messageListRef.value.scrollHeight
      }
    })
  },
  { deep: true }
)

async function handleSend(text: string) {
  await sendMessage(text, selectedKbId.value)
}

async function loadConversations() {
  try {
    const { public: { apiBase } } = useRuntimeConfig()
    const res = await fetch(`${apiBase}/chat/conversations`)
    const data = await res.json()
    // TODO: 对话列表展示
  } catch {
    // ignore
  }
}
</script>

<style scoped>
.chat-window {
  background: #f9fafb;
}
</style>
