<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>RAG 评测</h1>
        <p class="page-sub">基于 ragas 框架，自动评估知识库的检索质量与回答质量。</p>
      </div>
      <div class="head-actions">
        <div class="seg">
          <button :class="['seg-btn', tab === 'datasets' && 'active']" @click="tab = 'datasets'">
            测试集
          </button>
          <button :class="['seg-btn', tab === 'runs' && 'active']" @click="tab = 'runs'">
            评测运行
          </button>
        </div>
        <button class="btn btn-ghost" @click="loadAll" :disabled="loading">
          <AppIcon name="refresh" :size="15" /> 刷新
        </button>
      </div>
    </div>

    <!-- ============ 测试集 ============ -->
    <div v-if="tab === 'datasets'">
      <div class="toolbar">
        <button class="btn btn-primary" @click="openCreateDataset">
          <AppIcon name="plus" :size="15" /> 新建测试集
        </button>
        <span class="hint">测试集 = 一组「问题 + 标准答案」。可手动录入，或从知识库文档自动出题。</span>
      </div>

      <div v-if="!datasets.length" class="empty card">暂无测试集，点击「新建测试集」开始。</div>

      <div class="ds-grid">
        <div
          v-for="ds in datasets"
          :key="ds.id"
          class="card ds-card"
          :class="selectedDataset && selectedDataset.id === ds.id && 'active'"
          @click="openDataset(ds.id)"
        >
          <div class="ds-top">
            <div class="ds-name">{{ ds.name }}</div>
            <button class="icon-btn" title="删除" @click.stop="deleteDataset(ds.id)">
              <AppIcon name="trash" :size="15" />
            </button>
          </div>
          <div class="ds-meta">
            <span class="chip">{{ ds.case_count }} 条用例</span>
            <span class="chip" v-if="kbName(ds.kb_id)">{{ kbName(ds.kb_id) }}</span>
          </div>
          <div class="ds-desc" v-if="ds.description">{{ ds.description }}</div>
        </div>
      </div>

      <!-- 测试集详情 -->
      <div class="card detail" v-if="selectedDataset">
        <div class="detail-head">
          <h3>{{ selectedDataset.name }} · 用例 ({{ selectedDataset.case_count }})</h3>
          <div class="detail-actions">
            <button class="btn btn-ghost" @click="openGenerate(selectedDataset.id)">
              <AppIcon name="sparkles" :size="15" /> 从文档自动出题
            </button>
            <button class="btn btn-ghost" @click="openAddCase(selectedDataset.id)">
              <AppIcon name="plus" :size="15" /> 手动添加
            </button>
          </div>
        </div>

        <table class="tbl" v-if="selectedDataset.cases.length">
          <thead>
            <tr>
              <th style="width: 42%">问题</th>
              <th style="width: 42%">标准答案</th>
              <th style="width: 60px">来源</th>
              <th style="width: 50px"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in selectedDataset.cases" :key="c.id">
              <td class="wrap">{{ c.question }}</td>
              <td class="wrap">{{ c.reference || '—' }}</td>
              <td><span class="chip sm">{{ c.source === 'generated' ? '自动' : '手动' }}</span></td>
              <td>
                <button class="icon-btn" @click="deleteCase(selectedDataset.id, c.id)">
                  <AppIcon name="trash" :size="14" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty sm">该测试集暂无用例。</div>
      </div>
    </div>

    <!-- ============ 评测运行 ============ -->
    <div v-else>
      <div class="toolbar">
        <button class="btn btn-primary" @click="openCreateRun">
          <AppIcon name="play" :size="15" /> 新建评测
        </button>
        <span class="hint">评测会真实跑一遍 RAG 流水线，并用 LLM 逐项打分，耗时较长（后台执行）。</span>
      </div>

      <div v-if="!runs.length" class="empty card">暂无评测运行。</div>

      <div class="run-grid">
        <div
          v-for="r in runs"
          :key="r.id"
          class="card run-card"
          @click="openRun(r.id)"
        >
          <div class="run-top">
            <span class="status" :class="r.status">{{ statusText(r.status) }}</span>
            <span class="chip">{{ r.source === 'online' ? '线上采样' : '测试集' }}</span>
          </div>
          <div class="run-model">{{ r.model }}</div>
          <div class="run-metrics" v-if="r.metrics_summary">
            <div class="rm" v-for="m in metricKeys" :key="m">
              <span class="rm-label">{{ metricLabels[m] }}</span>
              <span class="rm-val">{{ fmt(r.metrics_summary?.[m]) }}</span>
            </div>
          </div>
          <div class="run-foot">
            <span>{{ r.sample_size }} 条</span>
            <span>{{ r.created_at?.slice(0, 16).replace('T', ' ') }}</span>
          </div>
        </div>
      </div>

      <!-- 运行详情 -->
      <div class="card detail" v-if="activeRun">
        <div class="detail-head">
          <h3>
            评测详情
            <span class="status" :class="activeRun.status">{{ statusText(activeRun.status) }}</span>
          </h3>
          <div class="detail-actions">
            <button class="btn btn-ghost" @click="exportRun(activeRun.id)">
              <AppIcon name="download" :size="15" /> 导出 CSV
            </button>
          </div>
        </div>

        <div class="summary-bar" v-if="activeRun.metrics_summary">
          <div class="sb" v-for="m in metricKeys" :key="m">
            <div class="sb-val">{{ fmt(activeRun.metrics_summary?.[m]) }}</div>
            <div class="sb-label">{{ metricLabels[m] }}</div>
          </div>
        </div>

        <div v-if="activeRun.status === 'failed'" class="err-box">{{ activeRun.error_message }}</div>

        <table class="tbl" v-if="activeRun.results && activeRun.results.length">
          <thead>
            <tr>
              <th style="width: 26%">问题</th>
              <th style="width: 22%">回答</th>
              <th style="width: 22%">标准答案</th>
              <th v-for="m in metricKeys" :key="m" style="width: 70px">{{ metricLabels[m] }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="res in activeRun.results" :key="res.id">
              <td class="wrap">{{ res.question }}</td>
              <td class="wrap">{{ res.answer || '—' }}</td>
              <td class="wrap">{{ res.reference || '—' }}</td>
              <td v-for="m in metricKeys" :key="m" :class="scoreCls((res as any)[m])">
                {{ fmt((res as any)[m]) }}
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else-if="activeRun.status !== 'failed'" class="empty sm">
          评测进行中，完成后将显示逐条结果…
        </div>
      </div>
    </div>

    <!-- ============ 弹窗：新建测试集 ============ -->
    <div class="modal-mask" v-if="showCreateDataset" @click.self="showCreateDataset = false">
      <div class="modal card">
        <h3>新建测试集</h3>
        <label class="fld">
          <span>名称</span>
          <input v-model="datasetForm.name" placeholder="例如：知识库A 评测集" />
        </label>
        <label class="fld">
          <span>关联知识库</span>
          <select v-model="datasetForm.kb_id">
            <option value="">不关联（仅手动录入）</option>
            <option v-for="kb in kbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
          </select>
        </label>
        <label class="fld">
          <span>描述</span>
          <textarea v-model="datasetForm.description" rows="2" placeholder="可选"></textarea>
        </label>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showCreateDataset = false">取消</button>
          <button class="btn btn-primary" @click="createDataset" :disabled="!datasetForm.name">创建</button>
        </div>
      </div>
    </div>

    <!-- ============ 弹窗：手动添加用例 ============ -->
    <div class="modal-mask" v-if="showAddCase" @click.self="showAddCase = false">
      <div class="modal card">
        <h3>手动添加用例</h3>
        <label class="fld">
          <span>问题</span>
          <textarea v-model="caseForm.question" rows="3" placeholder="输入问题"></textarea>
        </label>
        <label class="fld">
          <span>标准答案（可选，用于计算上下文/正确性指标）</span>
          <textarea v-model="caseForm.reference" rows="3" placeholder="输入标准答案"></textarea>
        </label>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showAddCase = false">取消</button>
          <button class="btn btn-primary" @click="addCase" :disabled="!caseForm.question">添加</button>
        </div>
      </div>
    </div>

    <!-- ============ 弹窗：自动出题 ============ -->
    <div class="modal-mask" v-if="showGenerate" @click.self="showGenerate = false">
      <div class="modal card">
        <h3>从知识库文档自动出题</h3>
        <p class="modal-tip">将随机抽取文档分片，调用 LLM 生成「问题 + 标准答案」。</p>
        <label class="fld">
          <span>生成数量：{{ genForm.num_cases }}</span>
          <input type="range" min="1" max="50" v-model.number="genForm.num_cases" />
        </label>
        <label class="fld">
          <span>抽样分片数：{{ genForm.sample }}</span>
          <input type="range" min="5" max="100" v-model.number="genForm.sample" />
        </label>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showGenerate = false">取消</button>
          <button class="btn btn-primary" @click="generateCases" :disabled="genLoading">
            {{ genLoading ? '生成中…' : '开始生成' }}
          </button>
        </div>
      </div>
    </div>

    <!-- ============ 弹窗：新建评测 ============ -->
    <div class="modal-mask" v-if="showCreateRun" @click.self="showCreateRun = false">
      <div class="modal card">
        <h3>新建评测运行</h3>
        <div class="seg sm">
          <button :class="['seg-btn', runForm.source === 'dataset' && 'active']" @click="runForm.source = 'dataset'">
            基于测试集
          </button>
          <button :class="['seg-btn', runForm.source === 'online' && 'active']" @click="runForm.source = 'online'">
            线上采样
          </button>
        </div>

        <label class="fld" v-if="runForm.source === 'dataset'">
          <span>测试集</span>
          <select v-model="runForm.dataset_id">
            <option value="">请选择测试集</option>
            <option v-for="ds in datasets" :key="ds.id" :value="ds.id">
              {{ ds.name }} ({{ ds.case_count }})
            </option>
          </select>
        </label>
        <label class="fld" v-else>
          <span>知识库</span>
          <select v-model="runForm.kb_id">
            <option value="">请选择知识库</option>
            <option v-for="kb in kbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
          </select>
          <span class="fld-sub">抽取该知识库最近的 {{ runForm.sample_size }} 条真实用户提问进行评测</span>
        </label>

        <label class="fld">
          <span>评判模型</span>
          <input v-model="runForm.model" placeholder="默认使用后端 EVAL_LLM_MODEL" />
        </label>
        <div class="fld-row">
          <label class="fld">
            <span>检索 top-k：{{ runForm.k }}</span>
            <input type="range" min="1" max="20" v-model.number="runForm.k" />
          </label>
          <label class="fld">
            <span>采样条数：{{ runForm.sample_size }}</span>
            <input type="range" min="1" max="100" v-model.number="runForm.sample_size" />
          </label>
        </div>

        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showCreateRun = false">取消</button>
          <button class="btn btn-primary" @click="createRun" :disabled="runLoading">
            {{ runLoading ? '提交中…' : '开始评测' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { evaluationApi, EvaluationDatasetDetail, EvaluationRun } from '@/api/evaluation'
import { knowledgeApi, KnowledgeBase } from '@/api/knowledge'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

const tab = ref<'datasets' | 'runs'>('datasets')
const loading = ref(false)
const kbs = ref<KnowledgeBase[]>([])
const datasets = ref<any[]>([])
const runs = ref<EvaluationRun[]>([])
const selectedDataset = ref<EvaluationDatasetDetail | null>(null)
const activeRun = ref<EvaluationRun | null>(null)

const metricKeys = ['faithfulness', 'answer_relevancy', 'context_precision', 'context_recall', 'answer_correctness']
const metricLabels: Record<string, string> = {
  faithfulness: '忠实度',
  answer_relevancy: '相关性',
  context_precision: '上下文精度',
  context_recall: '上下文召回',
  answer_correctness: '回答正确性',
}

// 弹窗状态
const showCreateDataset = ref(false)
const showAddCase = ref(false)
const showGenerate = ref(false)
const showCreateRun = ref(false)
const genLoading = ref(false)
const runLoading = ref(false)

const datasetForm = ref({ name: '', description: '', kb_id: '' })
const caseForm = ref({ question: '', reference: '' })
const genForm = ref({ num_cases: 10, sample: 30 })
const runForm = ref({
  source: 'dataset',
  dataset_id: '',
  kb_id: '',
  model: 'openai/deepseek-v3',
  sample_size: 20,
  k: 10,
})

let pollTimer: any = null

const kbName = (id?: string | null) => kbs.value.find((k) => k.id === id)?.name || ''

function fmt(v?: number | null) {
  if (v === undefined || v === null || Number.isNaN(v)) return '—'
  return Number(v).toFixed(2)
}
function scoreCls(v?: number | null) {
  if (v === undefined || v === null) return ''
  if (v >= 0.8) return 'good'
  if (v >= 0.5) return 'mid'
  return 'bad'
}
function statusText(s: string) {
  return { pending: '排队中', running: '运行中', done: '已完成', failed: '失败' }[s] || s
}

async function loadKbs() {
  try {
    const r = await knowledgeApi.list()
    kbs.value = r.items || []
  } catch (e: any) {
    /* ignore */
  }
}
async function loadDatasets() {
  datasets.value = await evaluationApi.listDatasets()
}
async function loadRuns() {
  runs.value = await evaluationApi.listRuns()
}
async function loadAll() {
  loading.value = true
  try {
    await Promise.all([loadKbs(), loadDatasets(), loadRuns()])
  } catch (e: any) {
    ui.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

async function openDataset(id: string) {
  try {
    selectedDataset.value = await evaluationApi.getDataset(id)
  } catch (e: any) {
    ui.error(e.message || '加载测试集失败')
  }
}
async function deleteDataset(id: string) {
  if (!confirm('确定删除该测试集及其用例？')) return
  try {
    await evaluationApi.deleteDataset(id)
    if (selectedDataset.value?.id === id) selectedDataset.value = null
    await loadDatasets()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}
async function openCreateDataset() {
  datasetForm.value = { name: '', description: '', kb_id: '' }
  showCreateDataset.value = true
}
async function createDataset() {
  try {
    await evaluationApi.createDataset(datasetForm.value)
    showCreateDataset.value = false
    await loadDatasets()
    ui.success('测试集已创建')
  } catch (e: any) {
    ui.error(e.message || '创建失败')
  }
}
async function openAddCase(id: string) {
  caseForm.value = { question: '', reference: '' }
  showAddCase.value = true
  ;(caseForm.value as any)._ds = id
}
async function addCase() {
  const dsId = (caseForm.value as any)._ds
  try {
    await evaluationApi.addCases(dsId, [{ question: caseForm.value.question, reference: caseForm.value.reference || undefined }])
    showAddCase.value = false
    await openDataset(dsId)
    await loadDatasets()
    ui.success('用例已添加')
  } catch (e: any) {
    ui.error(e.message || '添加失败')
  }
}
async function deleteCase(dsId: string, caseId: string) {
  try {
    await evaluationApi.deleteCase(dsId, caseId)
    await openDataset(dsId)
    await loadDatasets()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}
function openGenerate(id: string) {
  genForm.value = { num_cases: 10, sample: 30 }
  ;(genForm.value as any)._ds = id
  showGenerate.value = true
}
async function generateCases() {
  const dsId = (genForm.value as any)._ds
  genLoading.value = true
  try {
    const detail = await evaluationApi.generateCases(dsId, {
      num_cases: genForm.value.num_cases,
      sample: genForm.value.sample,
    })
    selectedDataset.value = detail
    showGenerate.value = false
    await loadDatasets()
    ui.success(`已生成 ${detail.case_count} 条用例`)
  } catch (e: any) {
    ui.error(e.message || '生成失败')
  } finally {
    genLoading.value = false
  }
}

function openCreateRun() {
  runForm.value = {
    source: 'dataset',
    dataset_id: datasets.value[0]?.id || '',
    kb_id: '',
    model: 'openai/deepseek-v3',
    sample_size: 20,
    k: 10,
  }
  showCreateRun.value = true
}
async function createRun() {
  runLoading.value = true
  try {
    const run = await evaluationApi.createRun({
      source: runForm.value.source,
      dataset_id: runForm.value.source === 'dataset' ? runForm.value.dataset_id : undefined,
      kb_id: runForm.value.source === 'online' ? runForm.value.kb_id : undefined,
      model: runForm.value.model || undefined,
      sample_size: runForm.value.sample_size,
      k: runForm.value.k,
    })
    showCreateRun.value = false
    tab.value = 'runs'
    await loadRuns()
    await openRun(run.id)
    ui.success('评测已提交，后台执行中')
  } catch (e: any) {
    ui.error(e.message || '提交失败')
  } finally {
    runLoading.value = false
  }
}
async function openRun(id: string) {
  try {
    activeRun.value = await evaluationApi.getRun(id)
    startPoll()
  } catch (e: any) {
    ui.error(e.message || '加载详情失败')
  }
}
function startPoll() {
  stopPoll()
  if (activeRun.value && (activeRun.value.status === 'pending' || activeRun.value.status === 'running')) {
    pollTimer = setInterval(async () => {
      try {
        const r = await evaluationApi.getRun(activeRun.value!.id)
        activeRun.value = r
        if (r.status === 'done' || r.status === 'failed') stopPoll()
      } catch {
        stopPoll()
      }
    }, 3000)
  }
}
function stopPoll() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

function exportRun(id: string) {
  const url = evaluationApi.exportRunUrl(id)
  window.open(url, '_blank')
}

onMounted(() => {
  loadAll()
})
onBeforeUnmount(stopPoll)
</script>

<style scoped>
.page {
  max-width: 1100px;
  margin: 0 auto;
}
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 18px;
  flex-wrap: wrap;
  gap: 12px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
}
.head-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.hint {
  color: var(--text-3);
  font-size: 12.5px;
}

/* 分段控件 */
.seg {
  display: inline-flex;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 3px;
}
.seg.sm {
  width: 100%;
  margin-bottom: 12px;
}
.seg-btn {
  border: none;
  background: transparent;
  color: var(--text-2);
  padding: 6px 14px;
  border-radius: 7px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 550;
}
.seg.sm .seg-btn {
  flex: 1;
}
.seg-btn.active {
  background: var(--solid-bg);
  color: var(--solid-fg);
}

/* 按钮 */
.btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: 13px;
  font-weight: 550;
  cursor: pointer;
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-primary {
  background: var(--solid-bg);
  color: var(--solid-fg);
  border-color: transparent;
}
.btn-ghost {
  background: transparent;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px 18px;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--text-3);
}
.empty.sm {
  padding: 20px;
  font-size: 13px;
}

/* 测试集网格 */
.ds-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.ds-card {
  cursor: pointer;
  transition: border-color 0.15s;
}
.ds-card.active {
  border-color: var(--solid-bg);
}
.ds-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.ds-name {
  font-weight: 650;
  font-size: 15px;
}
.ds-meta {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  flex-wrap: wrap;
}
.ds-desc {
  margin-top: 8px;
  color: var(--text-3);
  font-size: 12.5px;
}
.chip {
  background: var(--surface-2);
  color: var(--text-2);
  font-size: 11.5px;
  padding: 2px 9px;
  border-radius: 99px;
}
.chip.sm {
  font-size: 11px;
}

.icon-btn {
  border: none;
  background: transparent;
  color: var(--text-3);
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
}
.icon-btn:hover {
  background: var(--surface-2);
  color: var(--text);
}

.detail {
  margin-top: 8px;
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
  flex-wrap: wrap;
  gap: 10px;
}
.detail-head h3 {
  font-size: 16px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.detail-actions {
  display: flex;
  gap: 8px;
}

/* 表格 */
.tbl {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.tbl th {
  text-align: left;
  color: var(--text-3);
  font-weight: 550;
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
}
.tbl td {
  padding: 10px;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
}
.tbl .wrap {
  max-width: 320px;
  word-break: break-word;
  white-space: pre-wrap;
}
.good {
  color: #10b981;
  font-weight: 600;
}
.mid {
  color: #f59e0b;
  font-weight: 600;
}
.bad {
  color: #ef4444;
  font-weight: 600;
}

/* 运行卡片 */
.run-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.run-card {
  cursor: pointer;
  transition: border-color 0.15s;
}
.run-card:hover {
  border-color: var(--solid-bg);
}
.run-top {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.run-model {
  font-weight: 600;
  font-size: 14px;
}
.run-metrics {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 6px;
  margin: 10px 0;
}
.rm {
  text-align: center;
}
.rm-label {
  display: block;
  font-size: 10.5px;
  color: var(--text-3);
}
.rm-val {
  font-weight: 650;
  font-size: 14px;
}
.run-foot {
  display: flex;
  justify-content: space-between;
  color: var(--text-3);
  font-size: 12px;
}
.status {
  font-size: 11.5px;
  padding: 2px 9px;
  border-radius: 99px;
  font-weight: 600;
}
.status.pending {
  background: rgba(107, 107, 118, 0.15);
  color: #9ca3af;
}
.status.running {
  background: rgba(59, 130, 246, 0.15);
  color: #60a5fa;
}
.status.done {
  background: rgba(16, 185, 129, 0.15);
  color: #10b981;
}
.status.failed {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
}

.summary-bar {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
  margin-bottom: 16px;
}
.sb {
  text-align: center;
  background: var(--surface-2);
  border-radius: var(--radius-sm);
  padding: 12px 6px;
}
.sb-val {
  font-size: 20px;
  font-weight: 700;
}
.sb-label {
  font-size: 11.5px;
  color: var(--text-3);
  margin-top: 2px;
}
.err-box {
  background: rgba(239, 68, 68, 0.1);
  color: #fca5a5;
  padding: 12px;
  border-radius: var(--radius-sm);
  margin-bottom: 14px;
  font-size: 13px;
  white-space: pre-wrap;
}

/* 弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}
.modal {
  width: 440px;
  max-width: 92vw;
  max-height: 90vh;
  overflow: auto;
}
.modal h3 {
  font-size: 17px;
  margin-bottom: 14px;
}
.modal-tip {
  color: var(--text-3);
  font-size: 12.5px;
  margin: 0 0 12px;
}
.fld {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
  font-size: 13px;
  color: var(--text-2);
}
.fld-sub {
  color: var(--text-3);
  font-size: 11.5px;
}
.fld input,
.fld select,
.fld textarea {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 9px 11px;
  color: var(--text);
  font-size: 13px;
  font-family: inherit;
  resize: vertical;
}
.fld-row {
  display: flex;
  gap: 14px;
}
.fld-row .fld {
  flex: 1;
}
.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 6px;
}
</style>
