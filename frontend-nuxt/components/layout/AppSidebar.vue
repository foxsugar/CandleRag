<template>
  <aside class="sidebar w-60 bg-gray-50 border-r border-gray-200 flex flex-col h-full">
    <div class="p-4 border-b border-gray-200">
      <h1 class="text-lg font-bold text-gray-700 truncate">RAG + Agent</h1>
    </div>

    <nav class="flex-1 p-2 space-y-1 overflow-y-auto">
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

    <!-- 用户信息区域 (Phase 4) -->
    <div class="border-t border-gray-200">
      <!-- 已登录 -->
      <div v-if="isLoggedIn" class="p-3">
        <NuxtLink to="/settings" class="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors">
          <div class="w-7 h-7 rounded-full bg-blue-500 text-white flex-center text-xs font-bold flex-shrink-0">
            {{ username.charAt(0).toUpperCase() }}
          </div>
          <div class="flex-1 min-w-0">
            <div class="text-sm font-medium truncate">{{ username }}</div>
            <div class="text-xs text-gray-400 truncate">已登录</div>
          </div>
        </NuxtLink>
        <button
          class="w-full mt-1 px-3 py-1.5 text-xs text-gray-400 hover:text-red-500 text-left rounded hover:bg-red-50 transition-colors"
          @click="handleLogout"
        >
          退出登录
        </button>
      </div>
      <!-- 未登录 -->
      <div v-else class="p-3">
        <NuxtLink
          to="/login"
          class="flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-blue-500 hover:bg-blue-50 transition-colors"
        >
          <el-icon :size="16"><User /></el-icon>
          <span>登录 / 注册</span>
        </NuxtLink>
      </div>
      <div class="px-4 pb-2 text-xs text-gray-400 text-center">
        v1.0.0 - Phase 4
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import {
  ChatDotSquare, FolderOpened, Setting, DataAnalysis, User,
} from '@element-plus/icons-vue'
import { useAuth } from '~/composables/useAuth'

const route = useRoute()
const router = useRouter()
const { isLoggedIn, username, logout } = useAuth()

const navItems = [
  { path: '/chat', label: '对话', icon: ChatDotSquare },
  { path: '/knowledge', label: '知识库', icon: FolderOpened },
  { path: '/analytics', label: '数据分析', icon: DataAnalysis },
  { path: '/settings', label: '设置', icon: Setting },
]

function isActive(path: string) {
  return route.path.startsWith(path)
}

function handleLogout() {
  logout()
  router.push('/login')
}
</script>
