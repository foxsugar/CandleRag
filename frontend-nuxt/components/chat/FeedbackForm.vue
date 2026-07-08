<template>
  <div class="feedback-form mt-2">
    <template v-if="!submitted">
      <div class="flex items-center gap-1">
        <span class="text-xs text-gray-400 mr-1">评价：</span>
        <el-rate
          v-model="rating"
          :max="5"
          size="small"
          :colors="rateColors"
          @change="handleRate"
        />
        <el-tooltip content="提供更多反馈" placement="top">
          <el-button text size="small" class="ml-1" @click="showForm = !showForm">
            <el-icon :size="14"><ChatLineSquare /></el-icon>
          </el-button>
        </el-tooltip>
      </div>

      <div v-if="showForm" class="mt-2 p-3 bg-gray-50 rounded-lg">
        <el-select
          v-model="category"
          placeholder="反馈类别"
          size="small"
          class="w-full mb-2"
          clearable
        >
          <el-option label="准确性" value="accuracy" />
          <el-option label="相关性" value="relevance" />
          <el-option label="完整性" value="completeness" />
          <el-option label="清晰度" value="clarity" />
          <el-option label="其他" value="other" />
        </el-select>
        <el-input
          v-model="comment"
          type="textarea"
          :rows="2"
          placeholder="补充说明（可选）"
          size="small"
          maxlength="500"
          show-word-limit
        />
        <div class="flex justify-end mt-2">
          <el-button size="small" @click="showForm = false">取消</el-button>
          <el-button size="small" type="primary" :loading="submitting" @click="submitFeedback">
            提交反馈
          </el-button>
        </div>
      </div>
    </template>
    <div v-else class="text-xs text-green-500 flex items-center gap-1">
      <el-icon :size="12"><SuccessFilled /></el-icon>
      感谢您的反馈
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ChatLineSquare, SuccessFilled } from '@element-plus/icons-vue'
import { useAuth } from '~/composables/useAuth'

const props = defineProps<{
  messageId: string
}>()

const { authFetch } = useAuth()
const { public: { apiBase } } = useRuntimeConfig()

const rating = ref(0)
const category = ref('')
const comment = ref('')
const showForm = ref(false)
const submitted = ref(false)
const submitting = ref(false)

const rateColors = ['#f56c6c', '#e6a23c', '#f7d800', '#67c23a', '#409eff']

async function handleRate(val: number) {
  rating.value = val
  // 点击评分直接提交简单反馈
  await submitFeedback()
}

async function submitFeedback() {
  if (rating.value === 0) return
  submitting.value = true
  try {
    const res = await authFetch(`${apiBase}/feedback`, {
      method: 'POST',
      body: JSON.stringify({
        message_id: props.messageId,
        rating: rating.value,
        category: category.value || undefined,
        comment: comment.value || undefined,
      }),
    })
    if (res.ok) {
      submitted.value = true
    }
  } catch {
    // ignore feedback errors
  } finally {
    submitting.value = false
  }
}
</script>
