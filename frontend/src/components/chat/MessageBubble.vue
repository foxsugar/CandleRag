<template>
  <div class="msg" :class="isUser ? 'msg-user' : 'msg-ai'">
    <div class="msg-avatar" :class="isUser ? 'av-user' : 'av-ai'">
      <AppIcon :name="isUser ? 'user' : 'bot'" :size="18" />
    </div>

    <div class="msg-body">
      <div class="bubble" :class="{ 'bubble-user': isUser, 'bubble-error': error }">
        <div v-if="isUser" class="user-text">{{ content }}</div>
        <div v-else class="md" ref="mdRef" v-html="rendered" />
        <span v-if="isStreaming" class="cursor" />
      </div>

      <CitationCard v-if="citations && citations.length" :citations="citations" @open="$emit('open-citation', $event)" />
      <AgentThought v-if="agentThoughts && agentThoughts.length" :thoughts="agentThoughts" />

      <div v-if="!isUser && !isStreaming && messageId" class="msg-actions">
        <FeedbackBar :message-id="messageId" />
      </div>
      <div v-if="isUser && timestamp" class="msg-time">{{ fromNow(timestamp) }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import hljs from 'highlight.js/lib/common'
import AppIcon from '@/components/ui/AppIcon.vue'
import CitationCard from './CitationCard.vue'
import AgentThought from './AgentThought.vue'
import FeedbackBar from './FeedbackBar.vue'
import { renderMarkdown } from '@/utils/markdown'
import { fromNow } from '@/utils/format'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  citations?: any[]
  agentThoughts?: any[]
  isStreaming?: boolean
  timestamp?: string
  messageId?: string
  error?: boolean
}>()

const emit = defineEmits<{ (e: 'open-citation', citation: any): void }>()

const isUser = computed(() => props.role === 'user')
const rendered = computed(() => renderMarkdown(props.content || ''))
const mdRef = ref<HTMLElement | null>(null)

function highlight() {
  if (mdRef.value) {
    mdRef.value.querySelectorAll('pre code').forEach((el) => {
      hljs.highlightElement(el as HTMLElement)
    })
  }
}
watch(rendered, () => nextTick(highlight))
onMounted(() => nextTick(highlight))
</script>

<style scoped>
.msg {
  display: flex;
  gap: 13px;
  animation: fadeUp 0.3s ease both;
}
.msg-user {
  flex-direction: row-reverse;
}
.msg-avatar {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: #fff;
}
.av-user {
  background: var(--solid-bg);
  color: var(--solid-fg);
}
.av-ai {
  background: var(--surface-2);
  color: var(--text);
  border: 1px solid var(--border);
}
.msg-body {
  max-width: min(760px, 82%);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.msg-user .msg-body {
  align-items: flex-end;
}
.bubble {
  padding: 12px 15px;
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.65;
  box-shadow: var(--shadow-sm);
}
.bubble-user {
  background: var(--surface-2);
  color: var(--text);
  border-bottom-right-radius: 5px;
}
.msg-ai .bubble {
  background: transparent;
  border: none;
  padding: 0;
}
.bubble-error {
  background: color-mix(in srgb, var(--danger) 10%, transparent);
  border-color: color-mix(in srgb, var(--danger) 30%, transparent);
  color: var(--danger);
}
.user-text {
  white-space: pre-wrap;
  word-break: break-word;
}
.cursor {
  display: inline-block;
  width: 7px;
  height: 15px;
  background: var(--text);
  border-radius: 2px;
  margin-left: 2px;
  vertical-align: text-bottom;
  animation: pulse 1s ease-in-out infinite;
}
.msg-time {
  font-size: 11px;
  color: var(--text-3);
  padding: 0 4px;
}
.msg-actions {
  padding: 0 2px;
}
</style>
