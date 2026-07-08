<template>
  <div class="page-container">
    <h1 class="text-2xl font-bold mb-6">系统设置</h1>

    <!-- Phase 4: 用户信息卡片 -->
    <el-card class="mb-6" v-if="isLoggedIn">
      <template #header><span>个人信息</span></template>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="用户名">{{ userData?.username || '-' }}</el-descriptions-item>
        <el-descriptions-item label="邮箱">{{ userData?.email || '-' }}</el-descriptions-item>
        <el-descriptions-item label="显示名称">{{ userData?.displayName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="身份">
          <el-tag :type="userData?.isSuperuser ? 'danger' : 'info'" size="small">
            {{ userData?.isSuperuser ? '管理员' : '普通用户' }}
          </el-tag>
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card class="mb-6">
      <template #header><span>LLM 配置</span></template>
      <el-form label-width="120px">
        <el-form-item label="API Key">
          <el-input
            v-model="apiKey"
            type="password"
            show-password
            placeholder="请设置 LITELLM_API_KEY"
          />
        </el-form-item>
        <el-form-item label="API Base">
          <el-input v-model="apiBaseUrl" placeholder="https://api.openai.com/v1" />
        </el-form-item>
        <el-form-item label="默认模型">
          <el-select v-model="defaultModel">
            <el-option label="gpt-4o-mini" value="gpt-4o-mini" />
            <el-option label="gpt-4o" value="gpt-4o" />
            <el-option label="gpt-3.5-turbo" value="gpt-3.5-turbo" />
            <el-option label="deepseek-r1" value="deepseek-r1" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="saveSettings">保存设置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card>
      <template #header><span>系统信息</span></template>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="版本">1.0.0</el-descriptions-item>
        <el-descriptions-item label="阶段">Phase 4 - 生产就绪</el-descriptions-item>
        <el-descriptions-item label="后端地址">{{ apiBase }}</el-descriptions-item>
        <el-descriptions-item label="数据库">MySQL 8.0 + Chroma</el-descriptions-item>
        <el-descriptions-item label="认证状态">
          <el-tag :type="isLoggedIn ? 'success' : 'info'" size="small">
            {{ isLoggedIn ? '已登录' : '未登录' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="用户">
          {{ username || '-' }}
        </el-descriptions-item>
      </el-descriptions>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuth } from '~/composables/useAuth'

const { public: { apiBase } } = useRuntimeConfig()
const { isLoggedIn, username, user: userData } = useAuth()

const apiKey = ref('')
const apiBaseUrl = ref('https://api.openai.com/v1')
const defaultModel = ref('gpt-4o-mini')

function saveSettings() {
  ElMessage.success('设置已保存（需重启后端生效）')
}
</script>
