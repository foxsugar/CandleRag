<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="$emit('update:visible', $event)"
    title="创建知识库"
    width="500px"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
      <el-form-item label="名称" prop="name">
        <el-input v-model="form.name" placeholder="知识库名称" maxlength="200" />
      </el-form-item>
      <el-form-item label="描述">
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="3"
          placeholder="知识库描述（可选）"
        />
      </el-form-item>
      <el-form-item label="嵌入模型">
        <el-select v-model="form.embedding_model" style="width: 100%">
          <el-option label="BAAI/bge-large-zh-v1.5" value="BAAI/bge-large-zh-v1.5" />
          <el-option label="bge-m3" value="bge-m3" />
          <el-option label="text-embedding-3-small" value="text-embedding-3-small" />
          <el-option label="text-embedding-ada-002" value="text-embedding-ada-002" />
        </el-select>
      </el-form-item>
      <el-form-item label="切片大小">
        <el-input-number v-model="form.chunk_size" :min="128" :max="2048" :step="128" />
        <span class="ml-2 text-xs text-gray-400">字符</span>
      </el-form-item>
      <el-form-item label="重叠大小">
        <el-input-number v-model="form.chunk_overlap" :min="0" :max="512" :step="32" />
        <span class="ml-2 text-xs text-gray-400">字符</span>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="$emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="handleSubmit">
        创建
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  visible: boolean
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  'created': []
}>()

const formRef = ref()
const submitting = ref(false)

const form = reactive({
  name: '',
  description: '',
  embedding_model: 'BAAI/bge-large-zh-v1.5',
  chunk_size: 512,
  chunk_overlap: 128,
})

const rules = {
  name: [{ required: true, message: '请输入知识库名称', trigger: 'blur' }],
}

async function handleSubmit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const { public: { apiBase } } = useRuntimeConfig()
    const res = await fetch(`${apiBase}/knowledge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: form.name,
        description: form.description || null,
        embedding_model: form.embedding_model,
        chunk_strategy: {
          chunk_size: form.chunk_size,
          chunk_overlap: form.chunk_overlap,
        },
      }),
    })

    if (!res.ok) throw new Error('创建失败')

    ElMessage.success('知识库创建成功')
    emit('update:visible', false)
    emit('created')
  } catch (e: any) {
    ElMessage.error(e.message || '创建失败')
  } finally {
    submitting.value = false
  }
}
</script>
