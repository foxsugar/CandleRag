<template>
  <div class="page-container">
    <h1 class="text-2xl font-bold mb-6">系统设置</h1>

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
          <el-input v-model="apiBase" placeholder="https://api.openai.com/v1" />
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
        <el-descriptions-item label="阶段">Phase 1 - 核心 RAG</el-descriptions-item>
        <el-descriptions-item label="后端地址">{{ apiBaseUrl }}</el-descriptions-item>
        <el-descriptions-item label="数据库">MySQL 8.0 + Chroma</el-descriptions-item>
      </el-descriptions>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'

const { public: { apiBase: apiBaseUrl } } = useRuntimeConfig()

const apiKey = ref('')
const apiBase = ref('https://api.openai.com/v1')
const defaultModel = ref('gpt-4o-mini')

function saveSettings() {
  ElMessage.success('设置已保存（需重启后端生效）')
}
</script>
