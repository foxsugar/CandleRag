<template>
  <div class="page-container">
    <h1 class="text-2xl font-bold mb-6">数据分析</h1>
    <el-row :gutter="20">
      <el-col :span="6" v-for="stat in stats" :key="stat.label">
        <el-card shadow="hover" class="mb-4">
          <div class="text-center">
            <div class="text-3xl font-bold text-blue-500">{{ stat.value }}</div>
            <div class="text-sm text-gray-500 mt-1">{{ stat.label }}</div>
          </div>
        </el-card>
      </el-col>
    </el-row>
    <el-card>
      <template #header>
        <span>功能将在 Phase 3 完整实现</span>
      </template>
      <p class="text-gray-500 text-sm">数据分析面板将在后续迭代中提供对话统计、模型使用分布等图表。</p>
    </el-card>
  </div>
</template>

<script setup lang="ts">
const stats = [
  { label: '对话总数', value: 0 },
  { label: '消息总数', value: 0 },
  { label: '知识库数', value: 0 },
  { label: '文档总数', value: 0 },
]

onMounted(async () => {
  try {
    const { public: { apiBase } } = useRuntimeConfig()
    const res = await fetch(`${apiBase}/analytics/overview`)
    const data = await res.json()
    stats[0].value = data.total_conversations || 0
    stats[1].value = data.total_messages || 0
    stats[2].value = data.total_knowledge_bases || 0
    stats[3].value = data.total_documents || 0
  } catch {
    // ignore
  }
})
</script>
