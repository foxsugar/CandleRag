<template>
  <div class="auth-page">
    <div class="auth-aside">
      <div class="aside-inner">
        <div class="aside-brand">
          <div class="brand-logo"><AppIcon name="sparkles" :size="22" /></div>
          <span>RAG<b>·</b>Agent</span>
        </div>
        <h1>加入我们<br />开启智能问答</h1>
        <p>立即创建账号，构建属于你的企业级知识助手。</p>
        <ul class="aside-feats">
          <li><AppIcon name="check" :size="15" /> 免费创建知识库</li>
          <li><AppIcon name="check" :size="15" /> 上传文档自动向量化</li>
          <li><AppIcon name="check" :size="15" /> 可视化数据分析面板</li>
        </ul>
      </div>
      <div class="aside-glow" />
    </div>

    <div class="auth-form-wrap">
      <div class="auth-form">
        <h2>创建账号</h2>
        <p class="form-sub">填写信息以注册新账号</p>

        <form @submit.prevent="submit">
          <label class="field-label">用户名</label>
          <input v-model="username" class="input" placeholder="用于登录的用户名" autocomplete="username" />

          <label class="field-label" style="margin-top: 14px">昵称</label>
          <input v-model="displayName" class="input" placeholder="显示名称（可选）" />

          <label class="field-label" style="margin-top: 14px">邮箱</label>
          <input v-model="email" type="email" class="input" placeholder="you@example.com" autocomplete="email" />

          <label class="field-label" style="margin-top: 14px">密码</label>
          <input v-model="password" type="password" class="input" placeholder="至少 6 位" autocomplete="new-password" />

          <label class="field-label" style="margin-top: 14px">确认密码</label>
          <input v-model="confirm" type="password" class="input" placeholder="再次输入密码" autocomplete="new-password" />

          <button class="btn btn-primary submit" :disabled="loading" type="submit">
            <span v-if="loading" class="spin"><AppIcon name="agent" :size="16" /></span>
            <span v-else>注 册</span>
          </button>
        </form>

        <div class="auth-foot">
          已有账号？<router-link to="/login" class="link">去登录</router-link>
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
const displayName = ref('')
const email = ref('')
const password = ref('')
const confirm = ref('')
const loading = ref(false)

async function submit() {
  if (!username.value || !email.value || !password.value) {
    ui.warning('请填写用户名、邮箱和密码')
    return
  }
  if (password.value.length < 6) {
    ui.warning('密码至少 6 位')
    return
  }
  if (password.value !== confirm.value) {
    ui.warning('两次输入的密码不一致')
    return
  }
  loading.value = true
  try {
    await auth.register({
      username: username.value,
      email: email.value,
      password: password.value,
      display_name: displayName.value || username.value,
    })
    ui.success('注册成功')
    router.push('/chat')
  } catch (e: any) {
    ui.error(e.message || '注册失败')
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
  font-size: 36px;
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
  bottom: -160px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(99, 102, 241, 0.4), transparent 70%);
  filter: blur(30px);
}
.auth-form-wrap {
  width: 480px;
  max-width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 36px 40px;
  background: var(--surface);
  overflow-y: auto;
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
  margin-bottom: 22px;
}
.submit {
  width: 100%;
  height: 44px;
  margin-top: 22px;
  font-size: 15px;
  letter-spacing: 2px;
}
.auth-foot {
  text-align: center;
  margin-top: 20px;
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
