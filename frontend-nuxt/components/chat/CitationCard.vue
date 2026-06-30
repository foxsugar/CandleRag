<template>
  <div class="citation-card">
    <div class="flex items-center gap-1 mb-1 text-xs text-gray-500">
      <el-icon><Link /></el-icon>
      <span>引用来源 ({{ citations.length }})</span>
    </div>
    <div class="flex flex-wrap gap-1.5">
      <el-tag
        v-for="(cite, index) in citations"
        :key="index"
        size="small"
        round
        class="cursor-pointer hover:bg-blue-50"
        @click="showDetail(cite)"
      >
        [{{ index + 1 }}] {{ cite.document || '未知' }}
        <span class="ml-1 opacity-60">({{ (cite.score * 100).toFixed(0) }}%)</span>
      </el-tag>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Link } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  citations: any[]
}>()

function showDetail(cite: any) {
  ElMessage.info({
    message: cite.content || '无内容预览',
    duration: 5000,
  })
}
</script>
