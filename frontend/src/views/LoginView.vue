<template>
  <div class="auth-page">
    <div class="auth-aside">
      <div class="aside-inner">
        <div class="aside-brand">
          <div class="brand-logo"><AppIcon name="sparkles" :size="22" /></div>
          <span>RAG<b>·</b>Agent</span>
        </div>
        <h1>智能问答<br />从此更高效</h1>
        <p>融合检索增强生成（RAG）与 Agent 编排，让企业知识真正"活"起来。</p>
        <ul class="aside-feats">
          <li><AppIcon name="check" :size="15" /> 多知识库统一管理</li>
          <li><AppIcon name="check" :size="15" /> 流式问答 + 引用溯源</li>
          <li><AppIcon name="check" :size="15" /> Agent 多步推理与质量评估</li>
        </ul>
      </div>
      <div class="aside-glow" />
    </div>

    <div class="auth-form-wrap">
      <div class="auth-form">
        <h2>欢迎回来</h2>
        <p class="form-sub">登录以继续使用你的智能助手</p>

        <form @submit.prevent="submit">
          <label class="field-label">用户名</label>
          <input v-model="username" class="input" placeholder="请输入用户名" autocomplete="username" />

          <label class="field-label" style="margin-top: 16px">密码</label>
          <input v-model="password" type="password" class="input" placeholder="请输入密码" autocomplete="current-password" />

          <button class="btn btn-primary submit" :disabled="loading" type="submit">
            <span v-if="loading" class="spin"><AppIcon name="agent" :size="16" /></span>
            <span v-else>登 录</span>
          </button>
        </form>

        <div class="auth-foot">
          还没有账号？<router-link to="/register" class="link">立即注册</router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const username = ref('')
const password = ref('')
const loading = ref(false)

async function submit() {
  if (!username.value || !password.value) {
    ui.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    ui.success('登录成功')
    router.push('/chat')
  } catch (e: any) {
    ui.error(e.message || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.auth-page {
  min-height: 100vh;
  display: flex;
}
.auth-aside {
  flex: 1;
  background: linear-gradient(150deg, #1b2138 0%, #2a1f47 55%, #3b2566 100%);
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  padding: 0 64px;
}
.aside-inner {
  position: relative;
  z-index: 2;
  max-width: 420px;
  color: #fff;
}
.aside-brand {
  display: flex;
  align-items: center;
  gap: 11px;
  font-size: 20px;
  font-weight: 700;
  margin-bottom: 48px;
}
.aside-brand b {
  color: #a855f7;
}
.brand-logo {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: linear-gradient(135deg, #6366f1, #a855f7);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 8px 22px rgba(99, 102, 241, 0.5);
}
.aside-inner h1 {
  font-size: 38px;
  line-height: 1.2;
  margin-bottom: 16px;
}
.aside-inner p {
  color: #c3c9de;
  font-size: 15px;
  line-height: 1.7;
  margin-bottom: 28px;
}
.aside-feats {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.aside-feats li {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #dfe3f0;
  font-size: 14px;
}
.aside-feats :deep(.app-icon) {
  color: #a855f7;
}
.aside-glow {
  position: absolute;
  width: 480px;
  height: 480px;
  right: -120px;
  top: -120px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(168, 85, 247, 0.4), transparent 70%);
  filter: blur(30px);
}
.auth-form-wrap {
  width: 480px;
  max-width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px;
  background: var(--surface);
}
.auth-form {
  width: 100%;
  max-width: 340px;
}
.auth-form h2 {
  font-size: 26px;
  margin-bottom: 6px;
}
.form-sub {
  color: var(--text-2);
  margin-bottom: 28px;
}
.submit {
  width: 100%;
  height: 44px;
  margin-top: 24px;
  font-size: 15px;
  letter-spacing: 2px;
}
.auth-foot {
  text-align: center;
  margin-top: 22px;
  color: var(--text-2);
  font-size: 13.5px;
}
.link {
  color: var(--primary-600);
  font-weight: 600;
}
@media (max-width: 860px) {
  .auth-aside {
    display: none;
  }
  .auth-form-wrap {
    width: 100%;
  }
}
</style>
