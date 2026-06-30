<template>
  <aside class="sidebar w-60 bg-gray-50 border-r border-gray-200 flex flex-col h-full">
    <div class="p-4 border-b border-gray-200">
      <h1 class="text-lg font-bold text-gray-700 truncate">RAG + Agent</h1>
    </div>

    <nav class="flex-1 p-2 space-y-1">
      <NuxtLink
        v-for="item in navItems"
        :key="item.path"
        :to="item.path"
        class="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors"
        :class="isActive(item.path) ? 'bg-blue-50 text-blue-600 font-medium' : 'text-gray-600 hover:bg-gray-100'"
      >
        <el-icon :size="18"><component :is="item.icon" /></el-icon>
        <span>{{ item.label }}</span>
      </NuxtLink>
    </nav>

    <div class="p-4 border-t border-gray-200 text-xs text-gray-400 text-center">
      v1.0.0 - Phase 1
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ChatDotSquare, FolderOpened, Setting, DataAnalysis } from '@element-plus/icons-vue'

const route = useRoute()

const navItems = [
  { path: '/chat', label: '对话', icon: ChatDotSquare },
  { path: '/knowledge', label: '知识库', icon: FolderOpened },
  { path: '/analytics', label: '数据分析', icon: DataAnalysis },
  { path: '/settings', label: '设置', icon: Setting },
]

function isActive(path: string) {
  return route.path.startsWith(path)
}
</script>
