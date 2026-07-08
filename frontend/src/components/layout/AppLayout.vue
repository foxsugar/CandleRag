<template>
  <div class="layout">
    <Sidebar :open="mobileOpen" @navigate="mobileOpen = false" />
    <div v-if="mobileOpen" class="overlay" @click="mobileOpen = false" />
    <div class="layout-main">
      <Topbar @toggle="mobileOpen = !mobileOpen" />
      <main class="layout-content">
        <slot />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import Sidebar from './Sidebar.vue'
import Topbar from './Topbar.vue'

const mobileOpen = ref(false)
</script>

<style scoped>
.layout {
  display: flex;
  height: 100%;
  overflow: hidden;
}
.layout-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.layout-content {
  flex: 1;
  overflow-y: auto;
  padding: 22px 26px 40px;
}
.overlay {
  display: none;
}
@media (max-width: 900px) {
  .sidebar {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    transform: translateX(-100%);
    transition: transform 0.26s cubic-bezier(0.22, 1, 0.36, 1);
    box-shadow: var(--shadow-lg);
  }
  .sidebar.open {
    transform: translateX(0);
  }
  .overlay {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(8, 11, 20, 0.45);
    z-index: 25;
  }
  .layout-content {
    padding: 16px 14px 32px;
  }
}
</style>
