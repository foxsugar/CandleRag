<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>知识库</h1>
        <p class="page-sub">管理你的知识库，上传文档并自动向量化检索。</p>
      </div>
      <button class="btn btn-primary" @click="showCreate = true">
        <AppIcon name="plus" :size="16" /> 新建知识库
      </button>
    </div>

    <div v-if="loading" class="grid">
      <div v-for="n in 4" :key="n" class="card skeleton" style="height: 150px" />
    </div>
    <div v-else-if="!list.length" class="empty-card card">
      <div class="empty-ico"><AppIcon name="knowledge" :size="28" /></div>
      <h3>还没有知识库</h3>
      <p>创建第一个知识库，开始上传你的文档吧。</p>
      <button class="btn btn-primary" @click="showCreate = true">
        <AppIcon name="plus" :size="16" /> 新建知识库
      </button>
    </div>
    <div v-else class="grid">
      <div v-for="kb in list" :key="kb.id" class="kb-card card" @click="open(kb.id)">
        <div class="kb-top">
          <div class="kb-ico"><AppIcon name="knowledge" :size="20" /></div>
          <span class="badge" :class="kb.is_active ? 'badge-success' : 'badge-warning'">
            {{ kb.is_active ? '已启用' : '未启用' }}
          </span>
        </div>
        <h3 class="kb-name">{{ kb.name }}</h3>
        <p class="kb-desc">{{ kb.description || '暂无描述' }}</p>
        <div class="kb-meta">
          <span class="badge-primary">{{ kb.embedding_model }}</span>
          <span class="kb-date">{{ formatDate(kb.created_at) }}</span>
        </div>
        <div class="kb-actions" @click.stop>
          <button class="btn btn-ghost btn-sm" @click="open(kb.id)">
            <AppIcon name="doc" :size="14" /> 文档
          </button>
          <button class="icon-btn danger" @click="remove(kb)" title="删除">
            <AppIcon name="trash" :size="15" />
          </button>
        </div>
      </div>
    </div>

    <BaseModal v-model="showCreate" title="新建知识库" width="480">
      <label class="field-label">名称</label>
      <input v-model="form.name" class="input" placeholder="如：产品手册" />
      <label class="field-label" style="margin-top: 14px">描述</label>
      <textarea v-model="form.description" class="textarea" rows="3" placeholder="可选" />
      <template #footer>
        <button class="btn btn-ghost" @click="showCreate = false">取消</button>
        <button class="btn btn-primary" :disabled="creating" @click="create">
          <span v-if="creating" class="spin"><AppIcon name="agent" :size="15" /></span>
          <span v-else>创建</span>
        </button>
      </template>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import { knowledgeApi, type KnowledgeBase } from '@/api/knowledge'
import { formatDate } from '@/utils/format'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const ui = useUiStore()

const list = ref<KnowledgeBase[]>([])
const loading = ref(true)
const showCreate = ref(false)
const creating = ref(false)
const form = ref({ name: '', description: '' })

async function load() {
  loading.value = true
  try {
    const data = await knowledgeApi.list()
    list.value = data.items || []
  } catch (e: any) {
    ui.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

async function create() {
  if (!form.value.name.trim()) {
    ui.warning('请输入名称')
    return
  }
  creating.value = true
  try {
    await knowledgeApi.create({ name: form.value.name, description: form.value.description })
    ui.success('知识库已创建')
    showCreate.value = false
    form.value = { name: '', description: '' }
    await load()
  } catch (e: any) {
    ui.error(e.message || '创建失败')
  } finally {
    creating.value = false
  }
}

async function remove(kb: KnowledgeBase) {
  if (!confirm(`确定删除知识库「${kb.name}」？该操作不可恢复。`)) return
  try {
    await knowledgeApi.remove(kb.id)
    ui.success('已删除')
    await load()
  } catch (e: any) {
    ui.error(e.message || '删除失败')
  }
}

function open(id: string) {
  router.push(`/knowledge/${id}`)
}

onMounted(load)
</script>

<style scoped>
.page {
  max-width: 1100px;
  margin: 0 auto;
}
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 22px;
  gap: 16px;
}
.page-head h1 {
  font-size: 24px;
}
.page-sub {
  color: var(--text-2);
  margin: 4px 0 0;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.kb-card {
  padding: 18px;
  cursor: pointer;
  transition: transform 0.18s, box-shadow 0.18s, border-color 0.18s;
  display: flex;
  flex-direction: column;
}
.kb-card:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-md);
  border-color: var(--primary);
}
.kb-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.kb-ico {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  background: var(--primary-grad-soft);
  color: var(--primary-600);
  display: flex;
  align-items: center;
  justify-content: center;
}
.kb-name {
  font-size: 16px;
  margin: 14px 0 6px;
}
.kb-desc {
  color: var(--text-2);
  font-size: 13px;
  line-height: 1.5;
  flex: 1;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 38px;
}
.kb-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 12px 0;
  flex-wrap: wrap;
}
.kb-date {
  font-size: 11.5px;
  color: var(--text-3);
}
.kb-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  border-top: 1px solid var(--border);
  padding-top: 12px;
}
.icon-btn {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.icon-btn.danger:hover {
  color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 40%, transparent);
  background: color-mix(in srgb, var(--danger) 10%, transparent);
}
.empty-card {
  text-align: center;
  padding: 56px 20px;
}
.empty-ico {
  width: 64px;
  height: 64px;
  border-radius: 18px;
  background: var(--primary-grad-soft);
  color: var(--primary-600);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 16px;
}
.empty-card h3 {
  font-size: 18px;
  margin-bottom: 6px;
}
.empty-card p {
  color: var(--text-2);
  margin-bottom: 18px;
}
</style>
