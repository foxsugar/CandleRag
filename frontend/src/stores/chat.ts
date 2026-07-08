import { defineStore } from 'pinia'
import { ref } from 'vue'

// 全局聊天状态：对话列表 + Agent 配置 + 流式思考过程
export const useChatStore = defineStore('chat', () => {
  const conversations = ref<any[]>([])
  const agentMode = ref(false)
  const agentMaxRetries = ref(2)
  const agentEnableWebSearch = ref(false)

  // 流式生成期间的 Agent 思考 / 工具调用
  const agentThoughts = ref<any[]>([])
  const toolCalls = ref<any[]>([])

  function setConversations(list: any[]) {
    conversations.value = list
  }
  function addConversation(c: any) {
    conversations.value.unshift(c)
  }
  function toggleAgentMode(v: boolean) {
    agentMode.value = v
  }
  function setAgentMaxRetries(v: number) {
    agentMaxRetries.value = v
  }
  function setAgentEnableWebSearch(v: boolean) {
    agentEnableWebSearch.value = v
  }
  function addAgentThought(t: any) {
    agentThoughts.value.push(t)
  }
  function addToolCall(t: any) {
    toolCalls.value.push(t)
  }
  function resetAgentState() {
    agentThoughts.value = []
    toolCalls.value = []
  }

  return {
    conversations,
    agentMode,
    agentMaxRetries,
    agentEnableWebSearch,
    agentThoughts,
    toolCalls,
    setConversations,
    addConversation,
    toggleAgentMode,
    setAgentMaxRetries,
    setAgentEnableWebSearch,
    addAgentThought,
    addToolCall,
    resetAgentState,
  }
})
