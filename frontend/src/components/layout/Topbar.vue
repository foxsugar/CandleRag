<template>
  <header class="topbar">
    <button class="btn btn-icon btn-ghost topbar-menu" @click="$emit('toggle')">
      <AppIcon name="menu" />
    </button>
    <h2 class="topbar-title">{{ title }}</h2>

    <div class="topbar-spacer" />

    <button class="btn btn-icon btn-ghost" :title="isDark ? '切换到亮色' : '切换到暗色'" @click="toggleTheme">
      <AppIcon :name="isDark ? 'sun' : 'moon'" />
    </button>

    <template v-if="auth.user">
      <div class="user-menu">
        <button class="user-trigger" @click.stop="menuOpen = !menuOpen">
          <div class="avatar">{{ initial }}</div>
          <span class="user-name">{{ auth.user.display_name }}</span>
          <AppIcon name="chevron" :size="15" class="chev" />
        </button>
        <transition name="drop">
          <div v-if="menuOpen" class="user-dropdown card">
            <div class="user-info">
              <div class="user-name-lg">{{ auth.user.display_name }}</div>
              <div class="user-email">@{{ auth.user.username }}</div>
            </div>
            <button class="dropdown-item" @click="goSettings">
              <AppIcon name="settings" :size="16" /><span>账户设置</span>
            </button>
            <button class="dropdown-item danger" @click="logout">
              <AppIcon name="logout" :size="16" /><span>退出登录</span>
            </button>
          </div>
        </transition>
      </div>
    </template>
    <router-link v-else to="/login" class="btn btn-primary btn-sm">登录</router-link>
  </header>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'

defineEmits<{ (e: 'toggle'): void }>()

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const title = computed(() => (route.meta.title as string) || 'RAG + Agent')
const isDark = ref(document.documentElement.getAttribute('data-theme') === 'dark')
const menuOpen = ref(false)

const initial = computed(() => (auth.user?.display_name || auth.user?.username || 'U').charAt(0).toUpperCase())

function toggleTheme() {
  isDark.value = !isDark.value
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
  localStorage.setItem('rag_theme', isDark.value ? 'dark' : 'light')
}

function goSettings() {
  menuOpen.value = false
  router.push('/settings')
}
function logout() {
  menuOpen.value = false
  auth.logout()
  router.push('/login')
}

function onDocClick() {
  if (menuOpen.value) menuOpen.value = false
}
onMounted(() => document.addEventListener('click', onDocClick))
onUnmounted(() => document.removeEventListener('click', onDocClick))
</script>

<style scoped>
.topbar {
  height: var(--topbar-h);
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 18px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
  position: sticky;
  top: 0;
  z-index: 20;
}
.topbar-menu {
  display: none;
}
.topbar-title {
  font-size: 16px;
  font-weight: 650;
}
.topbar-spacer {
  flex: 1;
}
.user-menu {
  position: relative;
}
.user-trigger {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 5px 10px 5px 5px;
  border-radius: 99px;
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: pointer;
  transition: all 0.16s;
}
.user-trigger:hover {
  background: var(--surface-hover);
}
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--solid-bg);
  color: var(--solid-fg);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 13px;
}
.user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}
.chev {
  color: var(--text-3);
}
.user-dropdown {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  width: 210px;
  padding: 8px;
  z-index: 50;
}
.user-info {
  padding: 8px 10px 12px;
  border-bottom: 1px solid var(--border);
  margin-bottom: 6px;
}
.user-name-lg {
  font-weight: 650;
  font-size: 13.5px;
}
.user-email {
  font-size: 12px;
  color: var(--text-3);
}
.dropdown-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border: none;
  background: transparent;
  border-radius: 9px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 550;
  color: var(--text);
  text-align: left;
}
.dropdown-item:hover {
  background: var(--surface-hover);
}
.dropdown-item.danger {
  color: var(--danger);
}
.drop {
  position: relative;
}
.drop-enter-active,
.drop-leave-active {
  transition: all 0.16s ease;
}
.drop-enter-from,
.drop-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
@media (max-width: 900px) {
  .topbar-menu {
    display: inline-flex;
  }
  .user-name {
    display: none;
  }
}
</style>
