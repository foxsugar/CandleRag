<template>
  <div class="agent-thought">
    <el-collapse accordion>
      <el-collapse-item
        v-for="(thought, index) in thoughts"
        :key="index"
        :title="`步骤 ${index + 1}: ${thought.step || '思考'}`"
        name="index"
      >
        <div class="text-xs text-gray-600 space-y-1">
          <p v-if="thought.thought" class="text-gray-800">{{ thought.thought }}</p>
          <p v-if="thought.action">
            <span class="font-medium">操作：</span>{{ thought.action }}
          </p>
          <p v-if="thought.action_input">
            <span class="font-medium">输入：</span>{{ thought.action_input }}
          </p>
          <p v-if="thought.action_output">
            <span class="font-medium">结果：</span>{{ thought.action_output }}
          </p>
        </div>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  thoughts: any[]
}>()
</script>
