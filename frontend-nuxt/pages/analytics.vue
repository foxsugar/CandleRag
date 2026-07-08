<template>
  <div class="page-container">
    <h1 class="text-2xl font-bold mb-6">数据分析面板</h1>

    <!-- 总览统计卡片 -->
    <el-row :gutter="16" class="mb-6">
      <el-col :span="6" v-for="stat in overviewStats" :key="stat.label">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-card-inner">
            <div class="stat-icon" :style="{ background: stat.bgColor, color: stat.color }">
              <el-icon :size="22"><component :is="stat.icon" /></el-icon>
            </div>
            <div class="flex flex-col">
              <span class="stat-value">{{ stat.value }}</span>
              <span class="stat-label">{{ stat.label }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 图表区域 -->
    <el-row :gutter="16">
      <!-- 日趋势 -->
      <el-col :span="16" class="mb-4">
        <el-card shadow="hover">
          <template #header>
            <div class="flex items-center justify-between">
              <span class="font-bold">日趋势（最近 14 天）</span>
              <el-radio-group v-model="trendType" size="small">
                <el-radio-button value="conversations">对话</el-radio-button>
                <el-radio-button value="messages">消息</el-radio-button>
                <el-radio-button value="feedback">反馈</el-radio-button>
              </el-radio-group>
            </div>
          </template>
          <div ref="trendChartRef" class="chart-container"></div>
        </el-card>
      </el-col>

      <!-- 模型使用分布 -->
      <el-col :span="8" class="mb-4">
        <el-card shadow="hover">
          <template #header>
            <span class="font-bold">模型使用分布</span>
          </template>
          <div ref="modelChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Phase 4: 反馈统计 -->
    <el-row :gutter="16" class="mb-4">
      <el-col :span="12">
        <el-card shadow="hover">
          <template #header>
            <div class="flex items-center justify-between">
              <span class="font-bold">用户反馈统计</span>
              <el-tag type="success" size="small">Phase 4</el-tag>
            </div>
          </template>
          <div v-if="feedbackData" class="grid grid-cols-3 gap-4 text-center">
            <div>
              <div class="text-2xl font-bold text-blue-600">{{ feedbackData.total_feedback }}</div>
              <div class="text-xs text-gray-400 mt-1">总反馈数</div>
            </div>
            <div>
              <div class="text-2xl font-bold text-green-600">{{ feedbackData.average_rating }}</div>
              <div class="text-xs text-gray-400 mt-1">平均评分</div>
            </div>
            <div>
              <el-rate
                :model-value="Math.round(Number(feedbackData.average_rating || 0))"
                :max="5"
                disabled
                size="small"
                class="inline-block"
              />
              <div class="text-xs text-gray-400 mt-1">评分星级</div>
            </div>
          </div>
          <div v-if="feedbackData?.rating_distribution && Object.keys(feedbackData.rating_distribution).length > 0" class="mt-4">
            <div class="text-sm font-medium mb-2">评分分布</div>
            <div v-for="(count, rating) in feedbackData.rating_distribution" :key="rating" class="flex items-center gap-2 mb-1">
              <span class="text-xs w-4">{{ rating }}★</span>
              <el-progress
                :percentage="Math.round(Number(count) / Math.max(...Object.values(feedbackData.rating_distribution as any)) * 100)"
                :stroke-width="12"
                :color="rateColors[Number(rating) - 1]"
              />
              <span class="text-xs text-gray-400 w-6 text-right">{{ count }}</span>
            </div>
          </div>
          <div v-else class="text-center text-gray-400 py-4">
            暂无反馈数据
          </div>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card shadow="hover">
          <template #header>
            <span class="font-bold">文档状态</span>
          </template>
          <div v-if="overviewData" class="grid grid-cols-2 gap-4 text-center">
            <div>
              <div class="text-2xl font-bold text-green-600">{{ overviewData.indexed_documents }}</div>
              <div class="text-xs text-gray-400 mt-1">已索引</div>
            </div>
            <div>
              <div class="text-2xl font-bold text-orange-500">{{ overviewData.pending_documents }}</div>
              <div class="text-xs text-gray-400 mt-1">待处理</div>
            </div>
          </div>
          <div class="mt-4">
            <el-progress
              :percentage="indexProgress"
              :stroke-width="16"
              :text-inside="true"
              :color="indexProgress === 100 ? '#67c23a' : '#409eff'"
            >
              {{ indexProgress }}% 已索引
            </el-progress>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Token 消耗统计 -->
    <el-row :gutter="16">
      <el-col :span="24" class="mb-4">
        <el-card shadow="hover">
          <template #header>
            <span class="font-bold">系统运行概览</span>
          </template>
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="对话总数">
              <el-tag type="primary">{{ overviewData.total_conversations }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="消息总数">
              <el-tag type="success">{{ overviewData.total_messages }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="知识库数">
              <el-tag type="warning">{{ overviewData.total_knowledge_bases }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="文档总数">
              <el-tag type="info">{{ overviewData.total_documents }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="Token 总消耗">
              <el-tag type="danger">{{ formatNumber(overviewData.total_tokens) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="反馈总数">
              <el-tag type="success">{{ overviewData.total_feedback }}</el-tag>
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import {
  ChatDotSquare, ChatLineSquare, Collection, Document,
} from '@element-plus/icons-vue'
import * as echarts from 'echarts'

const { public: { apiBase } } = useRuntimeConfig()

// ── 数据类型 ──
interface OverviewData {
  total_conversations: number
  total_messages: number
  total_knowledge_bases: number
  total_documents: number
  total_tokens: number
  total_feedback: number
  indexed_documents: number
  pending_documents: number
}

interface DailyData {
  date: string
  conversations: number
  messages: number
  feedback: number
}

interface ModelUsage {
  model: string
  count: number
}

interface FeedbackData {
  total_feedback: number
  average_rating: number
  rating_distribution: Record<string, number>
}

// ── 状态 ──
const overviewData = ref<OverviewData>({
  total_conversations: 0,
  total_messages: 0,
  total_knowledge_bases: 0,
  total_documents: 0,
  total_tokens: 0,
  total_feedback: 0,
  indexed_documents: 0,
  pending_documents: 0,
})

const dailyData = ref<DailyData[]>([])
const modelUsage = ref<ModelUsage[]>([])
const feedbackData = ref<FeedbackData | null>(null)
const trendType = ref<'conversations' | 'messages' | 'feedback'>('conversations')
const loading = ref(false)

const trendChartRef = ref<HTMLDivElement>()
const modelChartRef = ref<HTMLDivElement>()
let trendChart: echarts.ECharts | null = null
let modelChart: echarts.ECharts | null = null

const rateColors = ['#f56c6c', '#e6a23c', '#f7d800', '#67c23a', '#409eff']

// ── 统计卡片 ──
const overviewStats = computed(() => [
  { label: '对话总数', value: overviewData.value.total_conversations, icon: ChatDotSquare, bgColor: '#eef2ff', color: '#4f46e5' },
  { label: '消息总数', value: overviewData.value.total_messages, icon: ChatLineSquare, bgColor: '#f0fdf4', color: '#16a34a' },
  { label: '知识库数', value: overviewData.value.total_knowledge_bases, icon: Collection, bgColor: '#fffbeb', color: '#d97706' },
  { label: '文档总数', value: overviewData.value.total_documents, icon: Document, bgColor: '#f0f9ff', color: '#0284c7' },
])

// 索引进度
const indexProgress = computed(() => {
  const total = overviewData.value.total_documents
  if (total === 0) return 0
  return Math.round(overviewData.value.indexed_documents / total * 100)
})

// ── 工具函数 ──
function formatNumber(n: number): string {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

// ── 获取数据 ──
async function fetchData() {
  loading.value = true
  try {
    const [overviewRes, dailyRes, modelsRes, feedbackRes] = await Promise.all([
      fetch(`${apiBase}/analytics/overview`),
      fetch(`${apiBase}/analytics/daily`),
      fetch(`${apiBase}/analytics/models`),
      fetch(`${apiBase}/analytics/feedback`),
    ])

    if (overviewRes.ok) {
      const data = await overviewRes.json()
      overviewData.value = {
        total_conversations: data.total_conversations || 0,
        total_messages: data.total_messages || 0,
        total_knowledge_bases: data.total_knowledge_bases || 0,
        total_documents: data.total_documents || 0,
        total_tokens: data.total_tokens || 0,
        total_feedback: data.total_feedback || 0,
        indexed_documents: data.indexed_documents || 0,
        pending_documents: data.pending_documents || 0,
      }
    }

    if (dailyRes.ok) {
      const data = await dailyRes.json()
      dailyData.value = data.daily_data || []
    }

    if (modelsRes.ok) {
      const data = await modelsRes.json()
      modelUsage.value = data.model_usage || []
    }

    if (feedbackRes.ok) {
      const data = await feedbackRes.json()
      feedbackData.value = {
        total_feedback: data.total_feedback || 0,
        average_rating: data.average_rating || 0,
        rating_distribution: data.rating_distribution || {},
      }
    }
  } catch (e) {
    console.error('Failed to fetch analytics data:', e)
  } finally {
    loading.value = false
  }
}

// ── 渲染图表 ──
function renderTrendChart() {
  if (!trendChartRef.value) return
  if (!trendChart) {
    trendChart = echarts.init(trendChartRef.value)
  }

  const labels = dailyData.value.map(d => d.date.slice(5))
  const values = dailyData.value.map(d => {
    if (trendType.value === 'conversations') return d.conversations
    if (trendType.value === 'messages') return d.messages
    return d.feedback || 0
  })
  const unit = trendType.value === 'conversations' ? '对话数' : trendType.value === 'messages' ? '消息数' : '反馈数'
  const color = trendType.value === 'conversations' ? '#4f46e5' : trendType.value === 'messages' ? '#16a34a' : '#e6a23c'

  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      axisLabel: { rotate: 45, fontSize: 11 },
    },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{
      type: 'line',
      data: values,
      smooth: true,
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color },
          { offset: 1, color: `${color}0d` },
        ]),
      },
      lineStyle: { color, width: 2 },
      itemStyle: { color },
    }],
  })
}

function renderModelChart() {
  if (!modelChartRef.value) return
  if (!modelChart) {
    modelChart = echarts.init(modelChartRef.value)
  }

  const data = modelUsage.value.length > 0
    ? modelUsage.value
    : [{ model: '暂无数据', count: 1 }]

  modelChart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [{
      type: 'pie',
      radius: ['30%', '70%'],
      center: ['50%', '55%'],
      data: data.map(m => ({
        name: m.model?.split('/').pop() || m.model,
        value: m.count,
      })),
      label: {
        formatter: '{b}\n{d}%',
        fontSize: 11,
      },
      emphasis: {
        itemStyle: {
          shadowBlur: 10,
          shadowOffsetX: 0,
          shadowColor: 'rgba(0, 0, 0, 0.5)',
        },
      },
    }],
  })
}

// ── 窗口尺寸适应 ──
function handleResize() {
  trendChart?.resize()
  modelChart?.resize()
}

// ── 生命周期 ──
onMounted(async () => {
  await fetchData()
  await nextTick()
  renderTrendChart()
  renderModelChart()
  window.addEventListener('resize', handleResize)
})

watch(trendType, () => {
  nextTick(renderTrendChart)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  modelChart?.dispose()
})
</script>

<style scoped>
.stat-card {
  transition: transform 0.2s, box-shadow 0.2s;
}
.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}
.stat-card-inner {
  display: flex;
  align-items: center;
  gap: 16px;
}
.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.stat-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.2;
}
.stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 2px;
}
.chart-container {
  width: 100%;
  height: 350px;
}
</style>
