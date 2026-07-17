<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>设置</h1>
        <p class="page-sub">管理你的账户信息与偏好。</p>
      </div>
    </div>

    <div class="cards">
      <!-- 账户信息 -->
      <section class="card sect">
        <h3 class="sect-title"><AppIcon name="user" :size="16" /> 账户信息</h3>
        <div v-if="auth.user" class="profile-head">
          <div class="avatar-lg">{{ initial }}</div>
          <div>
            <div class="pn">{{ auth.user.display_name }}</div>
            <div class="pu">@{{ auth.user.username }}</div>
          </div>
        </div>
        <label class="field-label">昵称</label>
        <input v-model="profile.display_name" class="input" />
        <label class="field-label" style="margin-top: 14px">邮箱</label>
        <input v-model="profile.email" type="email" class="input" />
        <button class="btn btn-primary btn-sm" style="margin-top: 16px" :disabled="savingProfile" @click="saveProfile">
          <span v-if="savingProfile" class="spin"><AppIcon name="agent" :size="14" /></span>
          <span v-else>保存资料</span>
        </button>
      </section>

      <!-- 安全 -->
      <section class="card sect">
        <h3 class="sect-title"><AppIcon name="lock" :size="16" /> 修改密码</h3>
        <label class="field-label">当前密码</label>
        <input v-model="pw.old_password" type="password" class="input" />
        <label class="field-label" style="margin-top: 14px">新密码</label>
        <input v-model="pw.new_password" type="password" class="input" />
        <button class="btn btn-primary btn-sm" style="margin-top: 16px" :disabled="savingPw" @click="savePw">
          <span v-if="savingPw" class="spin"><AppIcon name="agent" :size="14" /></span>
          <span v-else>更新密码</span>
        </button>
      </section>

      <!-- 外观 -->
      <section class="card sect">
        <h3 class="sect-title"><AppIcon name="sun" :size="16" /> 外观</h3>
        <div class="switch-row">
          <div>
            <div class="sr-title">深色模式</div>
            <div class="sr-desc">切换亮色 / 暗色主题</div>
          </div>
          <div class="switch" :class="{ on: isDark }" @click="toggleTheme" />
        </div>
        <div class="theme-presets">
          <button class="preset" :class="{ active: !isDark }" @click="setTheme(false)">
            <span class="preset-light" /> 亮色
          </button>
          <button class="preset" :class="{ active: isDark }" @click="setTheme(true)">
            <span class="preset-dark" /> 暗色
          </button>
        </div>
      </section>

      <!-- 智能记忆 -->
      <section class="card sect">
        <h3 class="sect-title"><AppIcon name="agent" :size="16" /> 智能记忆</h3>
        <div class="switch-row">
          <div>
            <div class="sr-title">启用长期记忆</div>
            <div class="sr-desc">系统将从对话中自动学习你的事实与偏好，用于个性化回答</div>
          </div>
          <div class="switch" :class="{ on: memoryEnabled }" @click="toggleMemory" />
        </div>
        <button class="btn btn-ghost btn-sm" style="margin-top: 8px" @click="goMemory">
          查看我的记忆
        </button>
      </section>

      <!-- 关于 -->
      <section class="card sect">
        <h3 class="sect-title"><AppIcon name="info" :size="16" /> 关于</h3>
        <div class="about-row"><span>系统名称</span><b>RAG + Agent 智能问答系统</b></div>
        <div class="about-row"><span>前端架构</span><b>Vue 3 · Vite（纯前端 SPA）</b></div>
        <div class="about-row"><span>后端</span><b>FastAPI · LangGraph</b></div>
        <div class="about-row"><span>渲染方式</span><b>客户端渲染（无 SSR）</b></div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { authApi } from '@/api/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()
const router = useRouter()
const memoryEnabled = ref(true)

const isDark = ref(document.documentElement.getAttribute('data-theme') === 'dark')
const initial = computed(() => (auth.user?.display_name || auth.user?.username || 'U').charAt(0).toUpperCase())

const profile = ref({ display_name: '', email: '' })
const savingProfile = ref(false)
const pw = ref({ old_password: '', new_password: '' })
const savingPw = ref(false)

function setTheme(dark: boolean) {
  isDark.value = dark
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
  localStorage.setItem('rag_theme', dark ? 'dark' : 'light')
}
function toggleTheme() {
  setTheme(!isDark.value)
}

async function saveProfile() {
  savingProfile.value = true
  try {
    await authApi.updateMe({ display_name: profile.value.display_name, email: profile.value.email })
    ui.success('资料已更新')
    await auth.fetchMe()
  } catch (e: any) {
    ui.error(e.message || '更新失败')
  } finally {
    savingProfile.value = false
  }
}

async function savePw() {
  if (!pw.value.old_password || !pw.value.new_password) {
    ui.warning('请填写完整')
    return
  }
  savingPw.value = true
  try {
    await authApi.changePassword({ old_password: pw.value.old_password, new_password: pw.value.new_password })
    ui.success('密码已更新')
    pw.value = { old_password: '', new_password: '' }
  } catch (e: any) {
    ui.error(e.message || '更新失败')
  } finally {
    savingPw.value = false
  }
}

function toggleMemory() {
  memoryEnabled.value = !memoryEnabled.value
  saveMemory()
}

async function saveMemory() {
  try {
    await authApi.updateMe({ memory_enabled: memoryEnabled.value })
    ui.success('记忆设置已更新')
    await auth.fetchMe()
  } catch (e: any) {
    ui.error(e.message || '更新失败')
  }
}

function goMemory() {
  router.push('/memory')
}

onMounted(() => {
  if (auth.user) {
    profile.value = { display_name: auth.user.display_name, email: auth.user.email }
    memoryEnabled.value = auth.user.memory_enabled
  }
})
</script>

<style scoped>
.page {
  max-width: 820px;
  margin: 0 auto;
}
.page-head {
  margin-bottom: 20px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
}
.cards {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.sect {
  padding: 18px 20px;
}
.sect-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  margin-bottom: 16px;
}
.profile-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.avatar-lg {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: var(--solid-bg);
  color: var(--solid-fg);
  font-weight: 700;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.pn {
  font-weight: 650;
  font-size: 15px;
}
.pu {
  font-size: 12.5px;
  color: var(--text-3);
}
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 0 14px;
}
.sr-title {
  font-weight: 600;
  font-size: 13.5px;
}
.sr-desc {
  font-size: 12px;
  color: var(--text-3);
  margin-top: 2px;
}
.theme-presets {
  display: flex;
  gap: 10px;
}
.preset {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px;
  border-radius: 11px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.preset.active {
  border-color: var(--primary);
  color: var(--primary-600);
  background: var(--primary-grad-soft);
}
.preset-light,
.preset-dark {
  width: 22px;
  height: 22px;
  border-radius: 7px;
  border: 1px solid var(--border-strong);
}
.preset-light {
  background: #ffffff;
}
.preset-dark {
  background: #171717;
}
.about-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 0;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
}
.about-row:last-child {
  border-bottom: none;
}
.about-row span {
  color: var(--text-3);
}
.about-row b {
  font-weight: 600;
}
@media (max-width: 720px) {
  .cards {
    grid-template-columns: 1fr;
  }
}
</style>
