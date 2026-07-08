<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>数据分析</h1>
        <p class="page-sub">系统使用情况的实时概览。</p>
      </div>
      <button class="btn btn-ghost" @click="loadAll" :disabled="loading">
        <AppIcon name="refresh" :size="15" /> 刷新
      </button>
    </div>

    <div class="stat-grid">
      <div v-for="s in stats" :key="s.label" class="stat-card card">
        <div class="stat-ico" :style="{ background: s.bg, color: s.color }">
          <AppIcon :name="s.icon" :size="20" />
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ formatNumber(s.value) }}</div>
          <div class="stat-label">{{ s.label }}</div>
        </div>
      </div>
    </div>

    <div class="chart-grid">
      <div class="card chart-card span-2">
        <div class="chart-head"><h3>近 14 天趋势</h3><span class="chart-sub">对话 / 消息 / 反馈</span></div>
        <EChart :option="trendOption" height="300px" />
      </div>
      <div class="card chart-card">
        <div class="chart-head"><h3>模型使用分布</h3></div>
        <EChart :option="modelOption" height="300px" />
      </div>
      <div class="card chart-card span-2">
        <div class="chart-head"><h3>用户反馈评分分布</h3><span class="chart-sub">平均评分 {{ avgRating }}</span></div>
        <EChart :option="ratingOption" height="260px" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EChart from '@/components/ui/EChart.vue'
import { analyticsApi } from '@/api/analytics'
import { formatNumber } from '@/utils/format'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const loading = ref(false)

const overview = ref<any>(null)
const daily = ref<any[]>([])
const models = ref<{ model: string; count: number }[]>([])
const feedback = ref<any>(null)

const avgRating = computed(() => (feedback.value?.average_rating ?? 0) || 0)

const stats = computed(() => [
  { label: '对话总数', value: overview.value?.total_conversations || 0, icon: 'chat', color: '#6366f1', bg: 'rgba(99,102,241,0.12)' },
  { label: '消息总数', value: overview.value?.total_messages || 0, icon: 'sparkles', color: '#a855f7', bg: 'rgba(168,85,247,0.12)' },
  { label: '知识库', value: overview.value?.total_knowledge_bases || 0, icon: 'knowledge', color: '#10b981', bg: 'rgba(16,185,129,0.12)' },
  { label: '文档总数', value: overview.value?.total_documents || 0, icon: 'doc', color: '#f59e0b', bg: 'rgba(245,158,11,0.14)' },
  { label: 'Token 消耗', value: overview.value?.total_tokens || 0, icon: 'agent', color: '#3b82f6', bg: 'rgba(59,130,246,0.12)' },
  { label: '用户反馈', value: overview.value?.total_feedback || 0, icon: 'star', color: '#ef4444', bg: 'rgba(239,68,68,0.12)' },
])

const AXIS = 'rgba(139,147,167,0.95)'
const SPLIT = 'rgba(139,147,167,0.16)'

const trendOption = computed(() => ({
  tooltip: { trigger: 'axis', backgroundColor: 'rgba(20,26,40,0.92)', borderWidth: 0, textStyle: { color: '#e8ecf5' } },
  legend: { data: ['对话', '消息', '反馈'], textStyle: { color: AXIS }, top: 0, right: 0 },
  grid: { left: 40, right: 16, top: 36, bottom: 28 },
  xAxis: {
    type: 'category',
    data: daily.value.map((d) => d.date.slice(5)),
    axisLine: { lineStyle: { color: SPLIT } },
    axisLabel: { color: AXIS, fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    axisLabel: { color: AXIS, fontSize: 11 },
    splitLine: { lineStyle: { color: SPLIT } },
  },
  series: [
    {
      name: '对话',
      type: 'line',
      smooth: true,
      data: daily.value.map((d) => d.conversations),
      itemStyle: { color: '#6366f1' },
      areaStyle: { color: 'rgba(99,102,241,0.14)' },
      showSymbol: false,
    },
    {
      name: '消息',
      type: 'line',
      smooth: true,
      data: daily.value.map((d) => d.messages),
      itemStyle: { color: '#a855f7' },
      areaStyle: { color: 'rgba(168,85,247,0.12)' },
      showSymbol: false,
    },
    {
      name: '反馈',
      type: 'line',
      smooth: true,
      data: daily.value.map((d) => d.feedback),
      itemStyle: { color: '#10b981' },
      showSymbol: false,
    },
  ],
}))

const modelOption = computed(() => ({
  tooltip: { trigger: 'item', backgroundColor: 'rgba(20,26,40,0.92)', borderWidth: 0, textStyle: { color: '#e8ecf5' } },
  legend: { bottom: 0, textStyle: { color: AXIS }, type: 'scroll' },
  series: [
    {
      type: 'pie',
      radius: ['42%', '70%'],
      center: ['50%', '44%'],
      itemStyle: { borderColor: '#ffffff', borderWidth: 2, borderRadius: 6 },
      label: { color: AXIS, fontSize: 11 },
      data: models.value.map((m, i) => ({
        name: m.model,
        value: m.count,
        itemStyle: { color: ['#6366f1', '#a855f7', '#10b981', '#f59e0b', '#3b82f6', '#ef4444'][i % 6] },
      })),
    },
  ],
}))

const ratingOption = computed(() => {
  const dist = feedback.value?.rating_distribution || {}
  const keys = Object.keys(dist)
  return {
    tooltip: { trigger: 'axis', backgroundColor: 'rgba(20,26,40,0.92)', borderWidth: 0, textStyle: { color: '#e8ecf5' } },
    grid: { left: 36, right: 16, top: 20, bottom: 28 },
    xAxis: {
      type: 'category',
      data: keys.length ? keys.map((k) => `${k} 星`) : ['暂无'],
      axisLine: { lineStyle: { color: SPLIT } },
      axisLabel: { color: AXIS, fontSize: 11 },
    },
    yAxis: { type: 'value', axisLabel: { color: AXIS, fontSize: 11 }, splitLine: { lineStyle: { color: SPLIT } } },
    series: [
      {
        type: 'bar',
        data: keys.length ? keys.map((k) => dist[k]) : [0],
        barWidth: '46%',
        itemStyle: {
          borderRadius: [6, 6, 0, 0],
          color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#a855f7' }, { offset: 1, color: '#6366f1' }] },
        },
      },
    ],
  }
})

async function loadAll() {
  loading.value = true
  try {
    const [o, d, m, f] = await Promise.all([
      analyticsApi.overview(),
      analyticsApi.daily(),
      analyticsApi.models(),
      analyticsApi.feedback(),
    ])
    overview.value = o
    daily.value = d.daily_data || []
    models.value = m.model_usage || []
    feedback.value = f
  } catch (e: any) {
    ui.error(e.message || '加载统计数据失败')
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)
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
  margin-bottom: 22px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}
.stat-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
}
.stat-ico {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.stat-label {
  font-size: 12.5px;
  color: var(--text-2);
  margin-top: 2px;
}
.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.chart-card {
  padding: 16px 18px;
}
.chart-card.span-2 {
  grid-column: span 2;
}
.chart-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
}
.chart-head h3 {
  font-size: 15px;
}
.chart-sub {
  font-size: 12px;
  color: var(--text-3);
}
@media (max-width: 760px) {
  .chart-grid {
    grid-template-columns: 1fr;
  }
  .chart-card.span-2 {
    grid-column: span 1;
  }
}
</style>
