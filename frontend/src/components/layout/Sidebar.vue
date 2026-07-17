<template>
  <aside class="sidebar" :class="{ open }">
    <div class="brand">
      <div class="brand-logo">
        <AppIcon name="logo" :size="20" />
      </div>
      <span class="brand-name">知识助手</span>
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
        <AppIcon name="lock" :size="15" />
        <span>数据仅用于本次问答</span>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'

defineProps<{ open?: boolean }>()
defineEmits<{ (e: 'navigate'): void }>()

const navItems = [
  { to: '/chat', icon: 'chat', label: '对话' },
  { to: '/knowledge', icon: 'knowledge', label: '知识库' },
  { to: '/analytics', icon: 'analytics', label: '统计' },
  { to: '/evaluation', icon: 'eval', label: '评测' },
  { to: '/agent', icon: 'agent', label: '智能体' },
  { to: '/memory', icon: 'agent', label: '我的记忆' },
]
</script>

<style scoped>
.sidebar {
  width: var(--sidebar-w);
  flex-shrink: 0;
  background: var(--sidebar-bg);
  border-right: 1px solid var(--border);
  color: var(--text);
  display: flex;
  flex-direction: column;
  padding: 14px 12px;
  position: relative;
  z-index: 30;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 8px 14px;
}
.brand-logo {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--solid-bg);
  color: var(--solid-fg);
  display: flex;
  align-items: center;
  justify-content: center;
}
.brand-name {
  font-size: 15px;
  font-weight: 650;
  color: var(--text);
  letter-spacing: 0.2px;
}
.nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 4px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 9px 11px;
  border-radius: var(--radius-sm);
  color: var(--text-2);
  font-size: 13.5px;
  font-weight: 550;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease;
}
.nav-item:hover {
  background: var(--surface-hover);
  color: var(--text);
}
.nav-item.active {
  background: var(--surface-hover);
  color: var(--text);
  font-weight: 600;
}
.nav-badge {
  margin-left: auto;
  background: var(--surface-2);
  color: var(--text-2);
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 99px;
}
.sidebar-foot {
  margin-top: auto;
  padding-top: 12px;
}
.sidebar-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  color: var(--text-3);
  padding: 8px 10px;
  border-radius: var(--radius-sm);
}
</style>
