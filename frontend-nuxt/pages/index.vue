<template>
  <div class="flex-center h-full text-gray-500">
    <div class="text-center">
      <div class="text-6xl mb-4 opacity-20">🤖</div>
      <h1 class="text-2xl font-bold text-gray-700 mb-2">RAG + Agent 智能问答系统</h1>
      <p class="mb-6">融合检索增强生成与智能代理的企业级问答系统</p>
      <el-button type="primary" size="large" @click="router.push('/chat')">
        开始对话
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
const router = useRouter()
</script>
