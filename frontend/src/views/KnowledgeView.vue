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
          <button class="btn btn-ghost btn-sm" @click="openUrl(kb)" title="从网页 URL 导入">
            <AppIcon name="link" :size="14" /> 网页
          </button>
          <button class="btn btn-ghost btn-sm" @click="openMembers(kb)" title="成员与权限">
            <AppIcon name="user" :size="14" /> 成员
          </button>
          <button class="btn btn-ghost btn-sm" @click="openShare(kb)" title="分享链接">
            <AppIcon name="link" :size="14" /> 分享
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

      <label class="field-label" style="margin-top: 14px">分块策略</label>
      <select v-model="form.chunk_strategy.type" class="input">
        <option value="recursive">递归字符（默认）</option>
        <option value="semantic">语义分块（按语义边界切，需 embedding 服务）</option>
        <option value="parent_child">父子分块（小块检索 + 大块返回）</option>
      </select>

      <div class="grid2">
        <div>
          <label class="field-label" style="margin-top: 10px">块大小</label>
          <input v-model.number="form.chunk_strategy.chunk_size" type="number" min="1" class="input" />
        </div>
        <div>
          <label class="field-label" style="margin-top: 10px">重叠</label>
          <input v-model.number="form.chunk_strategy.chunk_overlap" type="number" min="0" class="input" />
        </div>
      </div>

      <template v-if="form.chunk_strategy.type === 'parent_child'">
        <div class="grid2">
          <div>
            <label class="field-label" style="margin-top: 10px">父块大小</label>
            <input v-model.number="form.chunk_strategy.parent_size" type="number" min="1" class="input" />
          </div>
          <div>
            <label class="field-label" style="margin-top: 10px">子块大小</label>
            <input v-model.number="form.chunk_strategy.child_size" type="number" min="1" class="input" />
          </div>
        </div>
        <div>
          <label class="field-label" style="margin-top: 10px">子块重叠</label>
          <input v-model.number="form.chunk_strategy.child_overlap" type="number" min="0" class="input" />
        </div>
      </template>

      <template v-if="form.chunk_strategy.type === 'semantic'">
        <div>
          <label class="field-label" style="margin-top: 10px">断点阈值（越低越易切）</label>
          <input v-model.number="form.chunk_strategy.semantic_breakpoint_threshold" type="number" step="0.05" min="0" max="1" class="input" />
        </div>
      </template>

      <template #footer>
        <button class="btn btn-ghost" @click="showCreate = false">取消</button>
        <button class="btn btn-primary" :disabled="creating" @click="create">
          <span v-if="creating" class="spin"><AppIcon name="agent" :size="15" /></span>
          <span v-else>创建</span>
        </button>
      </template>
    </BaseModal>

    <BaseModal v-model="showUrl" :title="`从网页导入 · ${urlKb?.name || ''}`" width="480">
      <label class="field-label">网页 URL</label>
      <input v-model="urlText" class="input" placeholder="https://example.com/article" />
      <p class="url-hint">系统将抓取网页正文并自动切片、向量化后入库（复用文档处理流水线）。</p>
      <template #footer>
        <button class="btn btn-ghost" @click="showUrl = false">取消</button>
        <button class="btn btn-primary" :disabled="ingesting" @click="ingestUrl">
          <span v-if="ingesting" class="spin"><AppIcon name="link" :size="15" /></span>
          <span v-else>导入</span>
        </button>
      </template>
    </BaseModal>

    <!-- P2-9 成员管理 -->
    <BaseModal v-model="showMembers" :title="`成员与权限 · ${memberKb?.name || ''}`" width="560">
      <div v-if="memberLoading" class="muted">加载中…</div>
      <div v-else>
        <div class="member-row head">
          <span>用户</span><span>角色</span><span></span>
        </div>
        <div v-for="m in members" :key="m.id" class="member-row">
          <span class="member-name">{{ m.display_name || m.username || m.user_id }}</span>
          <select
            v-model="m.role"
            class="input input-sm"
            :disabled="m.role === 'owner'"
            @change="changeRole(m)"
          >
            <option v-for="r in kbRoles" :key="r" :value="r">{{ kbRoleLabel[r] }}</option>
          </select>
          <button
            class="icon-btn danger"
            :disabled="m.role === 'owner'"
            @click="kick(m)"
            title="移除"
          >
            <AppIcon name="trash" :size="14" />
          </button>
        </div>
        <div class="invite-box">
          <input v-model="inviteUserId" class="input" placeholder="输入用户 ID 邀请成员" />
          <select v-model="inviteRole" class="input input-sm">
            <option v-for="r in kbRoles" :key="r" :value="r">{{ kbRoleLabel[r] }}</option>
          </select>
          <button
            class="btn btn-primary btn-sm"
            :disabled="!inviteUserId.trim() || inviting"
            @click="invite"
          >
            {{ inviting ? '邀请中…' : '邀请' }}
          </button>
        </div>
      </div>
    </BaseModal>

    <!-- P2-9 分享链接 -->
    <BaseModal v-model="showShare" :title="`分享 · ${shareKb?.name || ''}`" width="560">
      <p class="muted">生成分享链接，他人凭链接即可访问该知识库（无需成为成员）。</p>
      <div class="invite-box">
        <select v-model="sharePermission" class="input input-sm">
          <option value="view">只读（仅检索 / 对话）</option>
          <option value="edit">可编辑（可上传文档、改设置）</option>
        </select>
        <button
          class="btn btn-primary btn-sm"
          :disabled="creatingShare"
          @click="createShare"
        >
          {{ creatingShare ? '生成中…' : '生成链接' }}
        </button>
      </div>
      <div v-if="shares.length" class="share-list">
        <div v-for="s in shares" :key="s.id" class="share-row">
          <div class="share-info">
            <span class="badge-primary">{{ s.permission === 'edit' ? '可编辑' : '只读' }}</span>
            <code class="share-token">{{ shareUrl(s.token) }}</code>
          </div>
          <div class="share-ops">
            <button class="btn btn-ghost btn-sm" @click="copyShare(s.token)">复制</button>
            <button class="icon-btn danger" @click="revokeShare(s)">
              <AppIcon name="trash" :size="14" />
            </button>
          </div>
        </div>
      </div>
      <p v-else class="muted">暂无分享链接。</p>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import { knowledgeApi, kbCollabApi, KB_ROLES, KB_ROLE_LABEL, type KnowledgeBase, type KBMember, type KBShare } from '@/api/knowledge'
import { formatDate } from '@/utils/format'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const ui = useUiStore()

const list = ref<KnowledgeBase[]>([])
const loading = ref(true)
const showCreate = ref(false)
const creating = ref(false)
const showUrl = ref(false)
const ingesting = ref(false)
const urlText = ref('')
const urlKb = ref<KnowledgeBase | null>(null)
const form = ref({
  name: '',
  description: '',
  chunk_strategy: {
    type: 'recursive',
    chunk_size: 512,
    chunk_overlap: 128,
    parent_size: 1024,
    child_size: 256,
    child_overlap: 64,
    semantic_breakpoint_threshold: 0.3,
  },
})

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
    await knowledgeApi.create({
      name: form.value.name,
      description: form.value.description,
      chunk_strategy: form.value.chunk_strategy,
    })
    ui.success('知识库已创建')
    showCreate.value = false
    form.value = {
      name: '',
      description: '',
      chunk_strategy: {
        type: 'recursive',
        chunk_size: 512,
        chunk_overlap: 128,
        parent_size: 1024,
        child_size: 256,
        child_overlap: 64,
        semantic_breakpoint_threshold: 0.3,
      },
    }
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

function openUrl(kb: KnowledgeBase) {
  urlKb.value = kb
  urlText.value = ''
  showUrl.value = true
}

async function ingestUrl() {
  if (!urlKb.value) return
  const url = urlText.value.trim()
  if (!/^https?:\/\//i.test(url)) {
    ui.warning('请输入合法的 http/https 链接')
    return
  }
  ingesting.value = true
  try {
    await knowledgeApi.ingestUrl(urlKb.value.id, url)
    ui.success('已提交网页导入，正在后台处理')
    showUrl.value = false
  } catch (e: any) {
    ui.error(e.message || '导入失败')
  } finally {
    ingesting.value = false
  }
}

// ── P2-9 KB 协作 / 权限 / 分享 ──
const showMembers = ref(false)
const memberKb = ref<KnowledgeBase | null>(null)
const members = ref<KBMember[]>([])
const memberLoading = ref(false)
const inviteUserId = ref('')
const inviteRole = ref<string>('viewer')
const inviting = ref(false)
const kbRoles = KB_ROLES
const kbRoleLabel = KB_ROLE_LABEL

const showShare = ref(false)
const shareKb = ref<KnowledgeBase | null>(null)
const shares = ref<KBShare[]>([])
const sharePermission = ref<string>('view')
const creatingShare = ref(false)

async function openMembers(kb: KnowledgeBase) {
  memberKb.value = kb
  showMembers.value = true
  await loadMembers(kb.id)
}

async function loadMembers(kbId: string) {
  memberLoading.value = true
  try {
    members.value = await kbCollabApi.listMembers(kbId)
  } catch (e: any) {
    ui.error(e.message || '加载成员失败')
  } finally {
    memberLoading.value = false
  }
}

async function changeRole(m: KBMember) {
  try {
    await kbCollabApi.updateMember(m.kb_id, m.user_id, m.role)
    ui.success('角色已更新')
  } catch (e: any) {
    ui.error(e.message || '更新失败')
    await loadMembers(m.kb_id)
  }
}

async function kick(m: KBMember) {
  if (!confirm(`移除成员 ${m.display_name || m.username || m.user_id}？`)) return
  try {
    await kbCollabApi.removeMember(m.kb_id, m.user_id)
    ui.success('已移除')
    await loadMembers(m.kb_id)
  } catch (e: any) {
    ui.error(e.message || '移除失败')
  }
}

async function invite() {
  if (!memberKb.value || !inviteUserId.value.trim()) return
  inviting.value = true
  try {
    await kbCollabApi.addMember(memberKb.value.id, inviteUserId.value.trim(), inviteRole.value)
    ui.success('已邀请')
    inviteUserId.value = ''
    await loadMembers(memberKb.value.id)
  } catch (e: any) {
    ui.error(e.message || '邀请失败')
  } finally {
    inviting.value = false
  }
}

async function openShare(kb: KnowledgeBase) {
  shareKb.value = kb
  showShare.value = true
  await loadShares(kb.id)
}

async function loadShares(kbId: string) {
  try {
    shares.value = await kbCollabApi.listShares(kbId)
  } catch (e: any) {
    ui.error(e.message || '加载分享失败')
  }
}

async function createShare() {
  if (!shareKb.value) return
  creatingShare.value = true
  try {
    await kbCollabApi.createShare(shareKb.value.id, sharePermission.value)
    ui.success('已生成分享链接')
    await loadShares(shareKb.value.id)
  } catch (e: any) {
    ui.error(e.message || '生成失败')
  } finally {
    creatingShare.value = false
  }
}

async function revokeShare(s: KBShare) {
  if (!confirm('撤销该分享链接？')) return
  try {
    await kbCollabApi.revokeShare(s.kb_id, s.id)
    ui.success('已撤销')
    await loadShares(s.kb_id)
  } catch (e: any) {
    ui.error(e.message || '撤销失败')
  }
}

function shareUrl(token: string) {
  const base = typeof window !== 'undefined' ? window.location.origin : ''
  return `${base}/chat?kb=${shareKb.value?.id || ''}&share=${token}`
}

async function copyShare(token: string) {
  try {
    await navigator.clipboard.writeText(shareUrl(token))
    ui.success('链接已复制')
  } catch {
    ui.warning('复制失败，请手动复制')
  }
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
.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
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
  flex-wrap: wrap;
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
.url-hint {
  color: var(--text-3);
  font-size: 12px;
  margin: 10px 0 0;
  line-height: 1.6;
}
.muted {
  color: var(--text-3);
  font-size: 13px;
}
.member-row {
  display: grid;
  grid-template-columns: 1fr 140px 40px;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--border);
}
.member-row.head {
  font-size: 12px;
  color: var(--text-3);
  border-bottom: 1px solid var(--border);
}
.member-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.invite-box {
  display: flex;
  gap: 8px;
  margin-top: 14px;
  flex-wrap: wrap;
}
.invite-box .input {
  flex: 1;
  min-width: 120px;
}
.input-sm {
  padding: 6px 8px;
  font-size: 13px;
}
.share-list {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.share-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.share-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.share-token {
  font-size: 11.5px;
  color: var(--text-2);
  background: var(--bg-soft);
  padding: 4px 8px;
  border-radius: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 320px;
}
.share-ops {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}
</style>
