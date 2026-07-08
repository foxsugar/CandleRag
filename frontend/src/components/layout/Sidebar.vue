<template>
  <aside class="sidebar" :class="{ open }">
    <div class="brand">
      <div class="brand-logo">
        <AppIcon name="sparkles" :size="20" />
      </div>
      <span class="brand-name">RAG<b>·</b>Agent</span>
    </div>

    <nav class="nav">
      <router-link
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        class="nav-item"
        active-class="active"
        @click="$emit('navigate')"
      >
        <AppIcon :name="item.icon" :size="19" />
        <span>{{ item.label }}</span>
        <span v-if="item.badge" class="nav-badge">{{ item.badge }}</span>
      </router-link>
    </nav>

    <div class="sidebar-foot">
      <div class="sidebar-tip">
        <AppIcon name="bot" :size="16" />
        <span>由 RAG + Agent 强力驱动</span>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'
import { useChatStore } from '@/stores/chat'

defineProps<{ open?: boolean }>()
defineEmits<{ (e: 'navigate'): void }>()

const chat = useChatStore()
const navItems = [
  { to: '/chat', icon: 'chat', label: '智能对话' },
  { to: '/knowledge', icon: 'knowledge', label: '知识库' },
  { to: '/analytics', icon: 'analytics', label: '数据分析' },
  { to: '/agent', icon: 'agent', label: 'Agent 管理' },
]
// 暴露对话数量（可选）
void chat
</script>

<style scoped>
.sidebar {
  width: var(--sidebar-w);
  flex-shrink: 0;
  background: linear-gradient(180deg, #1b2138 0%, #141a2c 100%);
  color: #c7cde0;
  display: flex;
  flex-direction: column;
  padding: 18px 14px;
  position: relative;
  z-index: 30;
}
.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 6px 8px 18px;
}
.brand-logo {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  background: linear-gradient(135deg, #6366f1, #a855f7);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  box-shadow: 0 6px 18px rgba(99, 102, 241, 0.5);
}
.brand-name {
  font-size: 17px;
  font-weight: 700;
  color: #fff;
  letter-spacing: 0.2px;
}
.brand-name b {
  color: #a855f7;
  margin: 0 1px;
}
.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 6px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 11px;
  color: #aab2cb;
  font-size: 13.5px;
  font-weight: 550;
  cursor: pointer;
  transition: all 0.16s ease;
  position: relative;
}
.nav-item:hover {
  background: rgba(255, 255, 255, 0.06);
  color: #fff;
}
.nav-item.active {
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.9), rgba(168, 85, 247, 0.9));
  color: #fff;
  box-shadow: 0 8px 20px rgba(99, 102, 241, 0.35);
}
.nav-item.active::before {
  content: '';
  position: absolute;
  left: -14px;
  top: 50%;
  transform: translateY(-50%);
  width: 4px;
  height: 22px;
  border-radius: 0 4px 4px 0;
  background: #a855f7;
}
.nav-badge {
  margin-left: auto;
  background: rgba(255, 255, 255, 0.15);
  color: #fff;
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 99px;
}
.sidebar-foot {
  margin-top: auto;
  padding-top: 14px;
}
.sidebar-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  color: #7e87a3;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.06);
  padding: 9px 11px;
  border-radius: 11px;
}
</style>
