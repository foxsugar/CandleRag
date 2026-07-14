<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>Agent 管理</h1>
        <p class="page-sub">配置 Agent 推理策略，查看执行追踪。</p>
      </div>
    </div>

    <div class="tabs">
      <button class="tab" :class="{ active: tab === 'configs' }" @click="tab = 'configs'">
        <AppIcon name="settings" :size="15" /> 配置管理
      </button>
      <button class="tab" :class="{ active: tab === 'traces' }" @click="tab = 'traces'">
        <AppIcon name="agent" :size="15" /> 执行追踪
      </button>
    </div>

    <!-- 配置管理 -->
    <div v-if="tab === 'configs'">
      <div class="toolbar">
        <span class="count">共 {{ configs.length }} 个配置</span>
        <button class="btn btn-primary btn-sm" @click="openCreate">
          <AppIcon name="plus" :size="15" /> 新建配置
        </button>
      </div>

      <div v-if="cfgLoading" class="rows">
        <div v-for="n in 3" :key="n" class="skeleton row" style="height: 64px" />
      </div>
      <div v-else-if="!configs.length" class="empty-card card">
        <AppIcon name="agent" :size="26" />
        <p>还没有 Agent 配置</p>
        <button class="btn btn-primary btn-sm" @click="openCreate">新建配置</button>
      </div>
      <div v-else class="rows">
        <div v-for="c in configs" :key="c.id" class="row card">
          <div class="row-main">
            <div class="row-title">
              {{ c.name }}
              <span v-if="c.is_active" class="badge badge-success">启用</span>
              <span v-else class="badge badge-warning">停用</span>
            </div>
            <div class="row-sub">{{ c.description || '无描述' }}</div>
            <div class="row-tags">
              <span class="badge-primary">{{ c.model_name }}</span>
              <span class="badge">温度 {{ c.temperature }}</span>
              <span class="badge">重试 {{ c.max_retries }}</span>
              <span v-for="t in c.tools" :key="t" class="badge">{{ t }}</span>
            </div>
          </div>
          <div class="row-ops">
            <button class="icon-btn" @click="openEdit(c)" title="编辑"><AppIcon name="edit" :size="15" /></button>
            <button class="icon-btn danger" @click="removeCfg(c)" title="删除"><AppIcon name="trash" :size="15" /></button>
          </div>
        </div>
      </div>
    </div>

    <!-- 执行追踪 -->
    <div v-else>
      <div class="toolbar">
        <span class="count">共 {{ traces.length }} 条追踪</span>
        <button class="btn btn-ghost btn-sm" @click="loadTraces" :disabled="trLoading">
          <AppIcon name="refresh" :size="14" /> 刷新
        </button>
      </div>
      <div v-if="trLoading" class="rows">
        <div v-for="n in 3" :key="n" class="skeleton row" style="height: 60px" />
      </div>
      <div v-else-if="!traces.length" class="empty-card card">
        <AppIcon name="agent" :size="26" />
        <p>暂无 Agent 执行记录</p>
      </div>
      <div v-else class="rows">
        <div v-for="t in traces" :key="t.message_id" class="row card clickable" @click="openTrace(t)">
          <div class="row-main">
            <div class="row-title">{{ t.content_preview || '(空回答)' }}</div>
            <div class="row-sub">
              {{ formatDate(t.created_at) }} · {{ t.model_name }} ·
              {{ (t.agent_trace || []).length }} 步推理
            </div>
          </div>
          <AppIcon name="chevron" :size="18" class="row-chev" />
        </div>
      </div>
    </div>

    <!-- 配置表单 -->
    <BaseModal v-model="showForm" :title="editing ? '编辑配置' : '新建配置'" width="520">
      <label class="field-label">名称</label>
      <input v-model="form.name" class="input" placeholder="配置名称" />
      <label class="field-label" style="margin-top: 14px">描述</label>
      <input v-model="form.description" class="input" placeholder="可选" />
      <div class="form-2col">
        <div>
          <label class="field-label" style="margin-top: 14px">模型</label>
          <input v-model="form.model_name" class="input" placeholder="openai/deepseek-v3" />
        </div>
        <div>
          <label class="field-label" style="margin-top: 14px">温度</label>
          <input v-model.number="form.temperature" type="number" step="0.1" min="0" max="2" class="input" />
        </div>
      </div>
      <div class="form-2col">
        <div>
          <label class="field-label" style="margin-top: 14px">最大重试</label>
          <input v-model.number="form.max_retries" type="number" min="0" max="10" class="input" />
        </div>
        <div>
          <label class="field-label" style="margin-top: 14px">工具（逗号分隔）</label>
          <input v-model="form.tools" class="input" placeholder="retriever,web_search" />
        </div>
      </div>
      <label class="field-label" style="margin-top: 14px">系统提示词</label>
      <textarea v-model="form.system_prompt" class="textarea" rows="3" placeholder="可选" />
      <template #footer>
        <button class="btn btn-ghost" @click="showForm = false">取消</button>
        <button class="btn btn-primary" :disabled="saving" @click="save">
          <span v-if="saving" class="spin"><AppIcon name="agent" :size="15" /></span>
          <span v-else>保存</span>
        </button>
      </template>
    </BaseModal>

    <!-- 追踪详情 -->
    <BaseModal v-model="showTrace" title="Agent 执行追踪" width="620">
      <div v-if="traceDetail" class="trace-detail">
        <div class="td-meta">
          <span class="badge-primary">{{ traceDetail.model_name }}</span>
          <span class="badge">{{ formatDate(traceDetail.created_at) }}</span>
          <span class="badge">延迟 {{ traceDetail.latency_ms }}ms</span>
        </div>
        <div class="td-section">回答内容</div>
        <div class="md td-content" v-html="renderMarkdown(traceDetail.content || '')" />
        <div v-if="traceDetail.citations?.length" class="td-section">引用 ({{ traceDetail.citations.length }})</div>
        <div v-for="(c, i) in traceDetail.citations" :key="i" class="td-cite">
          <b>{{ c.document }}</b> <span v-if="c.page">P{{ c.page }}</span> — {{ c.content }}
        </div>
        <div v-if="traceDetail.agent_trace?.length" class="td-section">推理步骤 ({{ traceDetail.agent_trace.length }})</div>
        <div v-for="(s, i) in traceDetail.agent_trace" :key="i" class="td-step">
          <span class="td-step-i">{{ i + 1 }}</span>
          <div>
            <div v-if="s.thought">{{ s.thought }}</div>
            <div v-if="s.action" class="td-action">动作：{{ s.action }}</div>
            <div v-if="s.action_output" class="td-out">输出：{{ s.action_output }}</div>
          </div>
        </div>
      </div>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import { agentApi, type AgentConfig } from '@/api/agent'
import { formatDate } from '@/utils/format'
import { renderMarkdown } from '@/utils/markdown'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const tab = ref<'configs' | 'traces'>('configs')

const configs = ref<AgentConfig[]>([])
const cfgLoading = ref(false)
const showForm = ref(false)
const editing = ref<string | null>(null)
const saving = ref(false)
const form = ref({
  name: '', description: '', model_name: 'openai/deepseek-v3',
  temperature: 0.7, max_retries: 2, tools: 'retriever', system_prompt: '',
})

const traces = ref<any[]>([])
const trLoading = ref(false)
const showTrace = ref(false)
const traceDetail = ref<any>(null)

async function loadConfigs() {
  cfgLoading.value = true
  try {
    const data = await agentApi.listConfigs()
    configs.value = data.items || []
  } catch (e: any) {
    ui.error(e.message || '加载配置失败')
  } finally {
    cfgLoading.value = false
  }
}

async function loadTraces() {
  trLoading.value = true
  try {
    const data = await agentApi.listTraces()
    traces.value = data.items || []
  } catch (e: any) {
    ui.error(e.message || '加载追踪失败')
  } finally {
    trLoading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = { name: '', description: '', model_name: 'openai/deepseek-v3', temperature: 0.7, max_retries: 2, tools: 'retriever', system_prompt: '' }
  showForm.value = true
}
function openEdit(c: AgentConfig) {
  editing.value = c.id
  form.value = {
    name: c.name, description: c.description || '', model_name: c.model_name,
    temperature: c.temperature, max_retries: c.max_retries,
    tools: (c.tools || []).join(','), system_prompt: c.system_prompt || '',
  }
  showForm.value = true
}

async function save() {
  if (!form.value.name.trim()) {
    ui.warning('请输入名称')
    return
  }
  saving.value = true
  const payload = {
    name: form.value.name,
    description: form.value.description,
    model_name: form.value.model_name,
    temperature: form.value.temperature,
    max_retries: form.value.max_retries,
    tools: form.value.tools.split(',').map((s) => s.trim()).filter(Boolean),
    system_prompt: form.value.system_prompt || null,
  }
  try {
    if (editing.value) await agentApi.updateConfig(editing.value, payload)
    else await agentApi.createConfig(payload)
    ui.success('已保存')
    showForm.value = false
    await loadConfigs()
  } catch (e: any) {
    ui.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function removeCfg(c: AgentConfig) {
  if (!confirm(`删除配置「${c.name}」？`)) return
  try {
    await agentApi.deleteConfig(c.id)
    ui.success('已删除')
    await loadConfigs()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}

async function openTrace(t: any) {
  try {
    traceDetail.value = await agentApi.getTrace(t.message_id)
    showTrace.value = true
  } catch (e: any) {
    ui.error(e.message || '加载详情失败')
  }
}

onMounted(() => {
  loadConfigs()
  loadTraces()
})
</script>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
}
.page-head {
  margin-bottom: 18px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
}
.tabs {
  display: flex;
  gap: 6px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--border);
}
.tab {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 10px 14px;
  border: none;
  background: transparent;
  color: var(--text-2);
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.tab.active {
  color: var(--primary-600);
  border-bottom-color: var(--primary);
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.count {
  font-size: 12.5px;
  color: var(--text-3);
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
}
.row.clickable {
  cursor: pointer;
}
.row.clickable:hover {
  border-color: var(--primary);
}
.row-main {
  flex: 1;
  min-width: 0;
}
.row-title {
  font-weight: 650;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.row-sub {
  font-size: 12.5px;
  color: var(--text-2);
  margin: 4px 0 8px;
}
.row-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.row-ops {
  display: flex;
  gap: 6px;
}
.row-chev {
  color: var(--text-3);
}
.icon-btn {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.icon-btn:hover {
  color: var(--primary-600);
  border-color: var(--primary);
}
.icon-btn.danger:hover {
  color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 40%, transparent);
  background: color-mix(in srgb, var(--danger) 10%, transparent);
}
.empty-card {
  text-align: center;
  padding: 44px 20px;
  color: var(--text-3);
}
.empty-card p {
  margin: 10px 0 14px;
}
.form-2col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.trace-detail {
  font-size: 13.5px;
}
.td-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.td-section {
  font-weight: 650;
  font-size: 13px;
  color: var(--text-2);
  margin: 14px 0 8px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
}
.td-content {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  max-height: 240px;
  overflow-y: auto;
}
.td-cite {
  font-size: 12.5px;
  color: var(--text-2);
  padding: 6px 10px;
  background: var(--surface-2);
  border-radius: 8px;
  margin-bottom: 6px;
}
.td-step {
  display: flex;
  gap: 10px;
  padding: 8px 0;
}
.td-step-i {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--primary-grad);
  color: var(--solid-fg);
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.td-action {
  color: var(--primary-600);
  font-weight: 600;
}
.td-out {
  color: var(--success);
}
</style>
