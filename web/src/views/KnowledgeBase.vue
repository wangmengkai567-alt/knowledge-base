<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useKnowledgeStore } from '@/stores/knowledge'
import KnowledgeCard from '@/components/Knowledge/KnowledgeCard.vue'
import PageHeader from '@/components/Common/PageHeader.vue'
import HoloDocument from '@/components/Visual/HoloDocument.vue'
import { usePointerGlow } from '@/hooks/usePointerGlow'
import type { KnowledgeBase, KnowledgeBasePayload } from '@/types'

const { onMove, onLeave } = usePointerGlow()
const router = useRouter()
const knowledge = useKnowledgeStore()

const iconOptions = [
  { value: 'folder', label: '文件夹' },
  { value: 'document', label: '文档' },
  { value: 'cpu', label: '智能' },
  { value: 'goods', label: '收藏' },
]

const dialogVisible = ref(false)
const isEdit = ref(false)
const form = reactive<KnowledgeBasePayload & { kbId?: number }>({
  name: '',
  description: '',
  icon: 'folder',
})

function enter(kbId: number) {
  if (!kbId || kbId <= 0) return
  router.push(`/knowledge/${kbId}/documents`)
}

function openCreate() {
  isEdit.value = false
  form.kbId = undefined
  form.name = ''
  form.description = ''
  form.icon = 'folder'
  dialogVisible.value = true
}

function openEdit(kb: KnowledgeBase) {
  isEdit.value = true
  form.kbId = kb.kbId
  form.name = kb.name
  form.description = kb.description
  form.icon = kb.icon || 'folder'
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请输入知识库名称')
    return
  }
  const payload: KnowledgeBasePayload = {
    name: form.name.trim(),
    description: form.description?.trim() || undefined,
    icon: form.icon,
  }
  if (isEdit.value && form.kbId != null) {
    await knowledge.update(form.kbId, payload)
    ElMessage.success('已保存修改')
  } else {
    await knowledge.create(payload)
    ElMessage.success('知识库已创建')
  }
  dialogVisible.value = false
}

async function onDelete(kb: KnowledgeBase) {
  try {
    await ElMessageBox.confirm(
      `确认删除知识库「${kb.name}」？将同时删除其中的文档、分块和向量索引，且不可恢复。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  await knowledge.remove(kb.kbId)
  ElMessage.success('已删除')
}

function onView(kb: KnowledgeBase) {
  enter(kb.kbId)
}
function onManage(kb: KnowledgeBase) {
  enter(kb.kbId)
}
function onEdit(kb: KnowledgeBase) {
  openEdit(kb)
}

knowledge.load()
</script>

<template>
  <div class="page-shell">
    <PageHeader title="知识库" :subtitle="`共 ${knowledge.kbs.length} 个知识库，点击卡片进入文档`">
      <el-button type="primary" :icon="Plus" @click="openCreate">新建知识库</el-button>
    </PageHeader>

    <div class="kb-deco glow-card" @pointermove="onMove" @pointerleave="onLeave">
      <div class="kb-deco__copy">
        <p class="kb-deco__eyebrow">KNOWLEDGE SPACE</p>
        <h3>让每一份知识，都成为可检索的星光</h3>
        <p>上传文档、构建索引，用自然语言与你的知识库对话。</p>
      </div>
      <HoloDocument compact />
    </div>

    <div
      v-loading="knowledge.loading"
      class="stagger-in grid min-h-[160px] grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
    >
      <KnowledgeCard
        v-for="(kb, i) in knowledge.kbs"
        :key="kb.kbId"
        :kb="kb"
        :index="i"
        @view="onView"
        @manage="onManage"
        @edit="onEdit"
        @delete="onDelete"
      />

      <button
        type="button"
        class="glow-card group flex min-h-[220px] flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[var(--line-strong)] bg-[rgba(14,28,68,0.42)] p-5 text-[var(--text-3)] transition hover:border-brand-400 hover:bg-[rgba(102,85,255,0.12)] hover:text-brand-300"
        @click="openCreate"
      >
        <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-[rgba(102,85,255,0.18)] shadow-[0_0_20px_rgba(102,85,255,0.25)] ring-1 ring-[var(--line)] transition group-hover:scale-105">
          <el-icon :size="22"><Plus /></el-icon>
        </span>
        <span class="mt-3 text-sm font-medium">添加知识库</span>
      </button>
    </div>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑知识库' : '添加知识库'" width="420px">
      <el-form label-width="84px" @submit.prevent>
        <el-form-item label="名称" required>
          <el-input
            v-model="form.name"
            maxlength="40"
            show-word-limit
            placeholder="如：产品技术文档库"
            @keyup.enter="save"
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
            placeholder="简要说明该知识库的用途（可选）"
          />
        </el-form-item>
        <el-form-item label="图标">
          <el-select v-model="form.icon" class="w-full">
            <el-option v-for="opt in iconOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="save">{{ isEdit ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.kb-deco {
  --mx: 70%;
  --my: 40%;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 150px;
  margin-bottom: 18px;
  padding: 18px 26px;
  overflow: hidden;
  border-radius: 20px;
  border: 1px solid var(--line);
  background:
    radial-gradient(ellipse 60% 140% at 88% 20%, rgba(0, 200, 255, 0.14), transparent 60%),
    linear-gradient(120deg, rgba(22, 34, 88, 0.72), rgba(10, 20, 52, 0.58));
  backdrop-filter: blur(16px);
}
.kb-deco::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: radial-gradient(320px circle at var(--mx) var(--my), rgba(140, 130, 255, 0.16), transparent 66%);
  opacity: 0;
  transition: opacity 300ms ease;
}
.kb-deco:hover::before { opacity: 1; }
.kb-deco__copy { position: relative; z-index: 1; min-width: 0; }
.kb-deco__eyebrow {
  margin: 0 0 6px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.24em;
  color: #7ca8ff;
}
.kb-deco h3 {
  margin: 0;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #f1f5ff;
}
.kb-deco__copy > p:last-child {
  margin: 8px 0 0;
  font-size: 12px;
  color: #94a3b8;
}
.kb-deco :deep(.holo-stage) { flex-shrink: 0; }
@media (max-width: 900px) {
  .kb-deco :deep(.holo-stage) { display: none; }
  .kb-deco { min-height: 110px; }
}
</style>
