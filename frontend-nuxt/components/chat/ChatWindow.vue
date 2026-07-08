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
          :message-id="msg.messageId"
        />
      </div>

      <!-- 正在生成的指示 -->
      <div v-if="isGenerating" class="mb-6">
        <MessageBubble
          role="assistant"
          :content="streamingContent"
          :is-streaming="true"
          :agent-thoughts="currentAgentThoughts"
        />
      </div>
    </div>

    <!-- 输入区域 -->
    <div class="border-t border-gray-200 p-4 bg-white">
      <!-- 控制栏：知识库选择 + Agent 模式切换 -->
      <div class="flex items-center gap-3 mb-3 flex-wrap">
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

        <!-- Agent 模式切换 -->
        <el-popover
          placement="top"
          :width="280"
          trigger="click"
        >
          <template #reference>
            <el-tag
              :type="agentMode ? 'warning' : 'info'"
              size="small"
              class="cursor-pointer"
              effect="plain"
            >
              <el-icon class="mr-1"><Cpu /></el-icon>
              {{ agentMode ? 'Agent 模式' : '普通模式' }}
            </el-tag>
          </template>
          <div class="space-y-3">
            <div class="flex items-center justify-between">
              <span class="text-sm font-medium">Agent 模式</span>
              <el-switch v-model="agentMode" size="small" />
            </div>
            <p class="text-xs text-gray-500">
              Agent 模式会启用多步推理、文档相关性评估和质量审核，产生更精准的回答。
            </p>
            <div v-if="agentMode" class="border-t pt-2 mt-2">
              <div class="flex items-center justify-between mb-2">
                <span class="text-xs text-gray-600">最大重试次数</span>
                <el-input-number
                  v-model="agentMaxRetries"
                  :min="0"
                  :max="5"
                  size="small"
                  style="width: 100px"
                />
              </div>
              <div class="flex items-center justify-between">
                <span class="text-xs text-gray-600">网络搜索（即将上线）</span>
                <el-switch
                  v-model="agentEnableWebSearch"
                  size="small"
                  disabled
                />
              </div>
            </div>
          </div>
        </el-popover>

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
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { Loading, Cpu } from '@element-plus/icons-vue'
import MessageBubble from '~/components/chat/MessageBubble.vue'
import ChatInput from '~/components/chat/ChatInput.vue'
import { useChat } from '~/composables/useChat'
import { useChatStore } from '~/stores/chatStore'

const { messages, isGenerating, streamingContent, agentThoughts, sendMessage } = useChat()
const chatStore = useChatStore()

const messageListRef = ref<HTMLElement | null>(null)
const selectedKbId = ref<string | undefined>(undefined)
const knowledgeBases = ref<any[]>([])

// Agent 模式绑定
const agentMode = computed({
  get: () => chatStore.agentMode,
  set: (val: boolean) => chatStore.toggleAgentMode(val),
})

const agentMaxRetries = computed({
  get: () => chatStore.agentMaxRetries,
  set: (val: number) => chatStore.setAgentMaxRetries(val),
})

const agentEnableWebSearch = computed({
  get: () => chatStore.agentEnableWebSearch,
  set: (val: boolean) => chatStore.setAgentEnableWebSearch(val),
})

// 当前正在生成的 Agent 思考
const currentAgentThoughts = computed(() => agentThoughts.value)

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
  await sendMessage(text, selectedKbId.value, agentMode.value)
}

async function loadConversations() {
  try {
    const { public: { apiBase } } = useRuntimeConfig()
    const res = await fetch(`${apiBase}/chat/conversations`)
    const data = await res.json()
    chatStore.setConversations(data.items || [])
  } catch {
    // ignore
  }
}
</script>

<style scoped>
.chat-window {
  background: #f9fafb;
}

.space-y-3 > * + * {
  margin-top: 0.75rem;
}
</style>
