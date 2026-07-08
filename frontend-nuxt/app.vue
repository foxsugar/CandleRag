<template>
  <div class="app-container h-screen flex overflow-hidden">
    <AppSidebar />
    <main class="flex-1 flex flex-col overflow-hidden">
      <NuxtPage />
    </main>
  </div>
</template>

<script setup lang="ts">
import AppSidebar from '~/components/layout/AppSidebar.vue'
import { useAuth } from '~/composables/useAuth'

// 初始化认证状态
useAuth()
</script>

<style>
html, body, #__nuxt {
  height: 100%;
  margin: 0;
  padding: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
}
</style>
