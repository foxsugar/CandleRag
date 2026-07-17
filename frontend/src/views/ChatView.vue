<template>
  <div class="chat-view">
    <!-- 会话列表 -->
    <aside class="conv-panel" :class="{ open: convOpen }">
      <button class="btn btn-primary new-chat" @click="newChat">
        <AppIcon name="plus" :size="16" /> 新建对话
      </button>
      <div class="conv-list">
        <div
          v-for="c in chatStore.conversations"
          :key="c.id"
          class="conv-item"
          :class="{ active: chat.currentConversationId.value === c.id }"
          @click="openConversation(c.id)"
        >
          <div class="conv-icon"><AppIcon name="chat" :size="15" /></div>
          <div class="conv-meta">
            <div class="conv-title">{{ c.title }}</div>
            <div class="conv-sub">{{ fromNow(c.updated_at) }} · {{ c.message_count }} 条</div>
          </div>
          <button class="conv-del" @click.stop="removeConversation(c.id)" title="删除">
            <AppIcon name="trash" :size="14" />
          </button>
        </div>
        <div v-if="!chatStore.conversations.length" class="conv-empty">暂无历史对话</div>
      </div>
    </aside>

    <div v-if="convOpen" class="conv-overlay" @click="convOpen = false" />

    <!-- 主对话区 -->
    <section class="chat-main">
      <div class="chat-toolbar">
        <button class="btn btn-icon btn-ghost conv-toggle" @click="convOpen = !convOpen">
          <AppIcon name="menu" />
        </button>

        <div class="kb-select">
          <AppIcon name="knowledge" :size="15" />
          <select v-model="selectedKbId" class="kb-dropdown" :disabled="searchAll">
            <option :value="undefined">不指定知识库（通用问答）</option>
            <option v-for="kb in knowledgeBases" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
          </select>
          <button
            class="cross-kb-toggle"
            :class="{ on: searchAll }"
            :disabled="!knowledgeBases.length"
            @click="searchAll = !searchAll"
            title="跨知识库全局检索：一次提问搜遍所有知识库"
          >
            <AppIcon name="search" :size="13" /> 跨库
          </button>
        </div>

        <button class="agent-toggle" :class="{ on: chatStore.agentMode }" @click.stop="agentPop = !agentPop">
          <AppIcon name="agent" :size="15" />
          <span>{{ chatStore.agentMode ? 'Agent 模式' : '普通模式' }}</span>
          <AppIcon name="chevron" :size="13" class="chev" :class="{ up: agentPop }" />
        </button>

        <transition name="drop">
          <div v-if="agentPop" class="agent-pop card" v-click-outside="() => (agentPop = false)">
            <div class="agent-pop-row">
              <div>
                <div class="agent-pop-title">Agent 模式</div>
                <div class="agent-pop-desc">开启后自动进行多步检索与推理，提升复杂问题的回答质量</div>
              </div>
              <div class="switch" :class="{ on: chatStore.agentMode }" @click="chatStore.toggleAgentMode(!chatStore.agentMode)" />
            </div>
            <div v-if="chatStore.agentMode" class="agent-pop-advanced">
              <div class="agent-pop-row">
                <span class="agent-pop-label">最大重试次数</span>
                <input
                  type="number"
                  min="0"
                  max="5"
                  class="input"
                  style="width: 72px"
                  v-model.number="agentRetries"
                />
              </div>
            </div>
          </div>
        </transition>

        <div class="toolbar-spacer" />
        <button class="btn btn-ghost btn-sm" @click="chat.clearMessages()" :disabled="chat.isGenerating.value">
          <AppIcon name="edit" :size="14" /> 清空
        </button>
      </div>

      <div ref="scrollRef" class="msg-scroll">
        <div v-if="!chat.messages.value.length" class="empty-state">
          <h2>有什么可以帮你的？</h2>
          <p>输入问题开始对话，可关联知识库获取更可靠的回答。</p>
          <div class="empty-suggest">
            <button v-for="q in suggestions" :key="q" class="suggest-chip" @click="quickSend(q)">
              {{ q }}
            </button>
          </div>
        </div>

        <div v-else class="msg-wrap">
          <MessageBubble
            v-for="(m, i) in chat.messages.value"
            :key="i"
            :role="m.role"
            :content="m.content"
            :citations="m.citations"
            :agent-thoughts="m.agentThoughts"
            :is-streaming="chat.isGenerating.value && i === chat.messages.value.length - 1 && m.role === 'assistant'"
            :timestamp="m.timestamp"
            :message-id="m.messageId"
            :error="m.error"
            @open-citation="openViewer"
          />
          <div v-if="chat.isGenerating.value" class="gen-status">
            <span class="gen-dot spin" />
            正在生成回答…
          </div>
        </div>
      </div>

      <div class="input-bar">
        <ChatInput
          :disabled="chat.isGenerating.value"
          @send="onSend"
          @stop="chat.cancelGeneration()"
        />
        <div class="input-hint">
          <span v-if="selectedKbId">已绑定知识库</span>
          <span v-if="chatStore.agentMode" class="hint-agent">Agent 模式已开启</span>
          <span v-if="shareToken" class="hint-share">分享链接访问中</span>
        </div>
      </div>
    </section>

    <!-- 引用来源深链查看器 -->
    <DocumentViewer
      v-if="viewer"
      :doc-id="viewer.docId"
      :page="viewer.page"
      :file-type="viewer.fileType"
      :filename="viewer.filename"
      :content="viewer.content"
      :highlights="viewer.highlights"
      :chunk-id="viewer.chunkId"
      :query="viewer.query"
      @close="viewer = null"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import MessageBubble from '@/components/chat/MessageBubble.vue'
import ChatInput from '@/components/chat/ChatInput.vue'
import DocumentViewer from '@/components/chat/DocumentViewer.vue'
import { useChat } from '@/composables/useChat'
import { useChatStore } from '@/stores/chat'
import { knowledgeApi, type KnowledgeBase } from '@/api/knowledge'
import { chatApi } from '@/api/chat'
import { fromNow } from '@/utils/format'
import { useUiStore } from '@/stores/ui'

const chat = useChat()
const chatStore = useChatStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const knowledgeBases = ref<KnowledgeBase[]>([])
const selectedKbId = ref<string | undefined>(undefined)
const searchAll = ref(false)
// P2-9: 通过分享链接访问时携带的 token
const shareToken = ref<string | undefined>(undefined)
const convOpen = ref(false)
const agentPop = ref(false)
const scrollRef = ref<HTMLElement | null>(null)

// 引用来源深链查看器状态
const viewer = ref<{
  docId: string
  page: number | null
  fileType?: string
  filename?: string
  content?: string
  highlights?: [number, number][]
  chunkId?: string
  query?: string
} | null>(null)

// 记录最近一次用户问题，用于查看器内高亮命中片段
const lastQuery = ref('')
watch(
  () => chat.messages.value,
  (msgs) => {
    const lastUser = [...msgs].reverse().find((m) => m.role === 'user')
    if (lastUser) lastQuery.value = lastUser.content
  },
  { deep: true },
)

function openViewer(c: any) {
  viewer.value = {
    docId: c.document_id,
    page: c.page ?? null,
    fileType: c.file_type,
    filename: c.document,
    content: c.content,
    highlights: c.highlights,
    chunkId: c.chunk_id,
    query: lastQuery.value,
  }
}

const agentRetries = computed({
  get: () => chatStore.agentMaxRetries,
  set: (v: number) => chatStore.setAgentMaxRetries(Math.max(0, Math.min(5, v || 0))),
})

const suggestions = [
  '请介绍一下这个系统的能力',
  '帮我总结知识库中的核心内容',
  '如何提升检索回答的准确性？',
]

function scrollToBottom() {
  nextTick(() => {
    if (scrollRef.value) scrollRef.value.scrollTop = scrollRef.value.scrollHeight
  })
}
watch([() => chat.messages.value, () => chat.streamingContent.value], scrollToBottom, { deep: true })

async function loadConversations() {
  try {
    const data = await chatApi.listConversations(0, 50)
    chatStore.setConversations(data.items || [])
  } catch {
    /* ignore */
  }
}

async function loadKnowledge() {
  try {
    const data = await knowledgeApi.list()
    knowledgeBases.value = data.items || []
  } catch {
    /* ignore */
  }
}

async function openConversation(id: string) {
  try {
    const conv = await chatApi.getConversation(id)
    chat.loadMessages(
      (conv.messages || []).map((m: any) => ({
        role: m.role,
        content: m.content,
        citations: m.citations || [],
        agentThoughts: m.agent_trace || [],
        timestamp: m.created_at,
        messageId: m.id,
      })),
    )
    // 设置当前对话 id（通过再次发送会沿用）
    chat.setConversationId(id)
  } catch (e: any) {
    ui.error(e.message || '加载对话失败')
  }
  convOpen.value = false
}

async function removeConversation(id: string) {
  try {
    await chatApi.deleteConversation(id)
    chatStore.setConversations(chatStore.conversations.filter((c) => c.id !== id))
    if ((chat.currentConversationId as any).value === id) chat.clearMessages()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}

function newChat() {
  chat.clearMessages()
  convOpen.value = false
}

function onSend(text: string) {
  chat.sendMessage(text, selectedKbId.value, chatStore.agentMode, {
    searchAll: searchAll.value,
    kbShareToken: shareToken.value,
  })
}

function quickSend(q: string) {
  onSend(q)
}

onMounted(async () => {
  await Promise.all([loadConversations(), loadKnowledge()])
  // P2-9: 支持通过分享链接直接进入对话（?kb=xxx&share=token）
  const qKb = route.query.kb as string | undefined
  const qShare = route.query.share as string | undefined
  if (qKb) selectedKbId.value = qKb
  if (qShare) shareToken.value = qShare
  const id = route.params.id as string | undefined
  if (id) await openConversation(id)
  scrollToBottom()
})

// 路由参数变化时同步
watch(
  () => route.params.id,
  async (id) => {
    if (id) await openConversation(id as string)
  },
)
</script>

<style scoped>
.chat-view {
  display: flex;
  height: 100%;
  gap: 16px;
}
.conv-panel {
  width: 260px;
  flex-shrink: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  display: flex;
  flex-direction: column;
  padding: 14px;
  box-shadow: var(--shadow-sm);
}
.new-chat {
  width: 100%;
}
.conv-list {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
  flex: 1;
}
.conv-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 11px;
  cursor: pointer;
  transition: background 0.15s;
  position: relative;
}
.conv-item:hover {
  background: var(--surface-hover);
}
.conv-item.active {
  background: var(--surface-hover);
}
.conv-icon {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--surface-2);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-2);
  flex-shrink: 0;
}
.conv-item.active .conv-icon {
  background: var(--solid-bg);
  color: var(--solid-fg);
}
.conv-meta {
  flex: 1;
  min-width: 0;
}
.conv-title {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.conv-sub {
  font-size: 11px;
  color: var(--text-3);
}
.conv-del {
  border: none;
  background: transparent;
  color: var(--text-3);
  cursor: pointer;
  opacity: 0;
  padding: 4px;
  border-radius: 6px;
  transition: all 0.15s;
}
.conv-item:hover .conv-del {
  opacity: 1;
}
.conv-del:hover {
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 12%, transparent);
}
.conv-empty {
  text-align: center;
  color: var(--text-3);
  font-size: 12.5px;
  padding: 24px 0;
}
.conv-overlay {
  display: none;
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
  min-width: 0;
}
.chat-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  position: relative;
}
.conv-toggle {
  display: none;
}
.kb-select {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 10px;
  height: 36px;
  border: 1px solid var(--border-strong);
  border-radius: 10px;
  color: var(--text-2);
  background: var(--surface);
}
.kb-dropdown {
  border: none;
  background: transparent;
  outline: none;
  color: var(--text);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  max-width: 220px;
}
.cross-kb-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 9px;
  border-radius: 8px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-3);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.cross-kb-toggle:hover:not(:disabled) {
  color: var(--text-2);
  border-color: var(--text-3);
}
.cross-kb-toggle.on {
  border-color: transparent;
  background: var(--accent-soft);
  color: var(--accent);
}
.cross-kb-toggle:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.agent-toggle {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 36px;
  padding: 0 12px;
  border-radius: 10px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.agent-toggle.on {
  border-color: transparent;
  background: var(--accent-soft);
  color: var(--accent);
}
.agent-toggle .chev {
  transition: transform 0.2s;
}
.agent-toggle .chev.up {
  transform: rotate(90deg);
}
.agent-pop {
  position: absolute;
  top: calc(100% + 8px);
  left: 16px;
  width: 290px;
  padding: 14px;
  z-index: 40;
  box-shadow: var(--shadow-lg);
}
.agent-pop-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.agent-pop-title {
  font-size: 13.5px;
  font-weight: 650;
}
.agent-pop-desc {
  font-size: 11.5px;
  color: var(--text-3);
  margin-top: 2px;
}
.agent-pop-advanced {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}
.agent-pop-label {
  font-size: 12.5px;
  color: var(--text-2);
}
.toolbar-spacer {
  flex: 1;
}
.msg-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 22px;
}
.msg-wrap {
  max-width: 860px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.empty-state {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  position: relative;
}
.empty-state h2 {
  font-size: 22px;
  margin-bottom: 8px;
}
.empty-state p {
  color: var(--text-2);
  max-width: 420px;
  margin: 0 0 20px;
}
.empty-suggest {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
}
.suggest-chip {
  padding: 8px 14px;
  border-radius: 99px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-2);
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.15s;
}
.suggest-chip:hover {
  border-color: var(--text-3);
  color: var(--text);
  background: var(--surface-hover);
}
.gen-status {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--text-2);
  padding-left: 49px;
}
.gen-dot {
  width: 14px;
  height: 14px;
  border: 2px solid var(--border-strong);
  border-top-color: var(--text-2);
  border-radius: 50%;
}
.input-bar {
  padding: 14px 18px 16px;
  border-top: 1px solid var(--border);
}
.input-hint {
  display: flex;
  gap: 12px;
  margin-top: 8px;
  font-size: 11.5px;
  color: var(--text-3);
  padding-left: 4px;
}
.hint-agent {
  color: var(--accent);
  font-weight: 600;
}
.drop-enter-active,
.drop-leave-active {
  transition: all 0.16s ease;
}
.drop-enter-from,
.drop-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

@media (max-width: 900px) {
  .conv-panel {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 60;
    border-radius: 0;
    transform: translateX(-100%);
    transition: transform 0.26s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .conv-panel.open {
    transform: translateX(0);
  }
  .conv-overlay {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(8, 11, 20, 0.45);
    z-index: 55;
  }
  .conv-toggle {
    display: inline-flex;
  }
}
</style>
