<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useKnowledgeStore } from '@/stores/knowledge'
import KnowledgeCard from '@/components/Knowledge/KnowledgeCard.vue'
import PageHeader from '@/components/Common/PageHeader.vue'
import KnowledgeUniverse from '@/components/Visual/KnowledgeUniverse.vue'
import { usePointerGlow } from '@/hooks/usePointerGlow'
import { usePagePointer } from '@/hooks/useMouseMotion'
import type { KnowledgeBase, KnowledgeBasePayload } from '@/types'

const { onMove, onLeave } = usePointerGlow()
const { root: pointerRoot, onMove: onPageMove } = usePagePointer()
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
  <div ref="pointerRoot" class="page-shell" @pointermove="onPageMove">
    <PageHeader title="知识库" :subtitle="`共 ${knowledge.kbs.length} 个知识库，点击卡片进入文档`">
      <el-button type="primary" :icon="Plus" @click="openCreate">新建知识库</el-button>
    </PageHeader>

    <div class="kb-deco glow-card" @pointermove="onMove" @pointerleave="onLeave">
      <div class="kb-deco__copy">
        <p class="kb-deco__eyebrow"><i />KNOWLEDGE SPACE</p>
        <h3>让每一份知识，都成为可检索的星光</h3>
        <p>上传文档、构建索引，用自然语言与你的知识库对话。</p>
        <div class="kb-deco__meta">
          <span><i class="is-live" /> 数据脉络实时同步</span>
          <span><i /> 向量 · 关键词双索引</span>
          <span><i /> 神经网络持续学习</span>
        </div>
      </div>
      <div class="kb-deco__visual">
        <KnowledgeUniverse />
      </div>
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
  align-items: stretch;
  gap: 12px;
  min-height: 300px;
  margin-bottom: 18px;
  padding: 22px 28px;
  overflow: hidden;
  border-radius: 24px;
  border: 1px solid rgba(140, 175, 255, 0.24);
  background:
    radial-gradient(ellipse 45% 120% at 88% 0%, rgba(0, 200, 255, 0.16), transparent 62%),
    radial-gradient(ellipse 32% 90% at 58% 100%, rgba(168, 85, 247, 0.14), transparent 66%),
    linear-gradient(120deg, rgba(18, 32, 86, 0.82), rgba(8, 18, 48, 0.7));
  backdrop-filter: blur(16px);
}
.kb-deco::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(340px circle at var(--mx) var(--my), rgba(140, 130, 255, 0.18), transparent 68%),
    repeating-linear-gradient(120deg, transparent 0 120px, rgba(120, 160, 255, 0.03) 120px 122px);
  opacity: 0;
  transition: opacity 380ms ease;
}
.kb-deco:hover::before { opacity: 1; }
.kb-deco::after {
  content: '';
  position: absolute;
  left: -20%;
  bottom: -60%;
  width: 90%;
  height: 110%;
  pointer-events: none;
  background: radial-gradient(ellipse, rgba(0, 200, 255, 0.12), transparent 62%);
  filter: blur(36px);
  animation: deco-breathe 10s ease-in-out infinite;
}
.kb-deco__copy {
  position: relative;
  z-index: 2;
  display: flex;
  width: 40%;
  max-width: 420px;
  min-width: 0;
  flex-direction: column;
  justify-content: center;
}
.kb-deco__eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 12px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.26em;
  color: #7ca8ff;
}
.kb-deco__eyebrow i,
.kb-deco__meta i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #00c8ff;
  box-shadow: 0 0 10px rgba(0, 200, 255, 0.8);
  animation: dot-pulse 2.6s ease-in-out infinite;
}
.kb-deco h3 {
  margin: 0;
  font-size: clamp(20px, 2vw, 27px);
  font-weight: 750;
  letter-spacing: -0.03em;
  line-height: 1.3;
  color: #f1f5ff;
  text-shadow: 0 0 28px rgba(102, 85, 255, 0.3);
}
.kb-deco__copy > p:not(.kb-deco__eyebrow) {
  margin: 12px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: #a8b6d8;
}
.kb-deco__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-top: 22px;
  font-size: 11px;
  color: #7f90b8;
}
.kb-deco__meta span { display: inline-flex; align-items: center; gap: 6px; }
.kb-deco__meta i { width: 4px; height: 4px; background: #8b7dff; box-shadow: 0 0 8px rgba(139, 125, 255, 0.7); }
.kb-deco__meta i.is-live { background: #10b981; box-shadow: 0 0 8px rgba(16, 185, 129, 0.8); }
.kb-deco__visual { position: relative; z-index: 1; width: 60%; min-width: 0; }
@keyframes deco-breathe { 0%, 100% { opacity: 0.45; transform: translateX(0); } 50% { opacity: 0.9; transform: translateX(8%); } }
@keyframes dot-pulse { 0%, 100% { opacity: 0.4; transform: scale(0.85); } 50% { opacity: 1; transform: scale(1.2); } }
@media (max-width: 1100px) {
  .kb-deco__visual { width: 54%; }
  .kb-deco__copy { width: 46%; }
}
@media (max-width: 900px) {
  .kb-deco { min-height: 150px; padding: 18px 20px; }
  .kb-deco__visual { display: none; }
  .kb-deco__copy { width: 100%; max-width: none; }
  .kb-deco__meta { margin-top: 14px; }
}
</style>
