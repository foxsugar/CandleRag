<template>
  <div class="message-bubble flex gap-3" :class="{ 'flex-row-reverse': isUser }">
    <!-- 头像 -->
    <div
      class="avatar w-8 h-8 rounded-full flex-center text-white text-sm flex-shrink-0"
      :class="isUser ? 'bg-blue-500' : 'bg-green-500'"
    >
      {{ isUser ? 'U' : 'AI' }}
    </div>

    <!-- 内容 -->
    <div class="max-w-3xl" :class="isUser ? 'text-right' : 'text-left'">
      <div
        class="inline-block px-4 py-3 rounded-lg text-sm leading-relaxed"
        :class="isUser ? 'bg-blue-500 text-white rounded-tr-none' : 'bg-white border border-gray-200 rounded-tl-none shadow-sm'"
      >
        <!-- AI 消息使用 Markdown 渲染 -->
        <div v-if="isUser" class="whitespace-pre-wrap text-left">{{ content }}</div>
        <div v-else class="prose prose-sm max-w-none text-left" v-html="renderedContent"></div>

        <!-- 流式打字光标 -->
        <span v-if="isStreaming" class="inline-block w-0.5 h-4 bg-gray-500 animate-pulse ml-0.5"></span>
      </div>

      <!-- 引用来源 -->
      <div v-if="citations && citations.length > 0" class="mt-2">
        <CitationCard :citations="citations" />
      </div>

      <!-- Agent 思考过程 -->
      <div v-if="agentThoughts && agentThoughts.length > 0" class="mt-2">
        <AgentThought :thoughts="agentThoughts" />
      </div>

      <div v-if="isUser" class="text-xs text-gray-400 mt-1">
        {{ timestamp }}
      </div>

      <!-- Phase 4: 用户反馈 -->
      <div v-if="!isUser && !isStreaming && messageId" class="mt-1">
        <FeedbackForm :message-id="messageId" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import CitationCard from '~/components/chat/CitationCard.vue'
import AgentThought from '~/components/chat/AgentThought.vue'
import FeedbackForm from '~/components/chat/FeedbackForm.vue'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  citations?: any[]
  agentThoughts?: any[]
  isStreaming?: boolean
  timestamp?: string
  messageId?: string
}>()

const isUser = computed(() => props.role === 'user')

// 渲染 Markdown
const renderedContent = computed(() => {
  const marked = (useNuxtApp() as any).$marked
  if (!marked) return `<p>${escapeHtml(props.content)}</p>`
  return marked.parse(props.content || '')
})

function escapeHtml(text: string): string {
  const div = document.createElement('div')
  div.appendChild(document.createTextNode(text))
  return div.innerHTML
}
</script>

<style scoped>
.prose pre {
  background: #f5f5f5;
  border-radius: 6px;
  padding: 12px;
  overflow-x: auto;
}
.prose code {
  font-size: 0.875em;
}
.prose p {
  margin: 0.5em 0;
}
</style>
