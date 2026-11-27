<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, computed, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import IngestionStatus from '@/components/Knowledge/IngestionStatus.vue'
import type { IngestionStage } from '@/types'
import { ArrowLeft, Collection } from '@element-plus/icons-vue'
import { usePointerGlow } from '@/hooks/usePointerGlow'
import { documentApi } from '@/api/document'
import DocumentPreview from '@/components/Knowledge/DocumentPreview.vue'
import { EMBEDDING_STATUS_LABEL } from '@/types'
import { renderDoc, type TocItem } from '@/utils/markdown'
import type { Chunk, DocDetail } from '@/types'

const props = defineProps<{ kbId: string; docId: string }>()
const router = useRouter()
const route = useRoute()
const kbId = computed(() => Number(props.kbId))
const docId = computed(() => Number(props.docId))
const glow = usePointerGlow()

const doc = ref<DocDetail | null>(null)
const chunks = ref<Chunk[]>([])
const loading = ref(false)
const selected = ref<Chunk | null>(null)
const retrying = ref(false)

async function retry(stage?: IngestionStage) {
  retrying.value = true
  try {
    const result = await documentApi.retry(kbId.value, docId.value, stage)
    if (result.ingestionStatus === 'ready') ElMessage.success('入库完成')
    else ElMessage.warning('请查看各阶段状态与错误')
  } finally {
    retrying.value = false
    await load()
  }
}

// 基于完整文档（parsed_content）整体渲染 Markdown，并抽取标题生成目录。
// 不再拼接各 chunk（切块含 overlap，拼接会产生重复 / 断行乱码）。
const rendered = computed<{ html: string; toc: TocItem[] }>(() => {
  if (!doc.value?.fullContent) return { html: '', toc: [] }
  return renderDoc(doc.value.fullContent)
})
const mergedHtml = computed(() => rendered.value.html)
const toc = computed(() => rendered.value.toc)

const activeHeading = ref('')
let tocObserver: IntersectionObserver | null = null

function observeToc() {
  tocObserver?.disconnect()
  if (!('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  tocObserver = new IntersectionObserver((entries) => {
    const visible = entries.filter(e => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
    if (visible[0]) activeHeading.value = visible[0].target.id
  }, { rootMargin: '-12% 0px -72% 0px', threshold: 0 })
  toc.value.forEach(h => {
    const el = document.getElementById(h.id)
    if (el) tocObserver?.observe(el)
  })
}
watch(toc, () => nextTick(observeToc))
onBeforeUnmount(() => tocObserver?.disconnect())

function embedTag(status: number) {
  if (status === 1) return 'success'
  if (status === 2) return 'danger'
  return 'info'
}

// 点击目录：正文滚动到对应标题，右侧"知识块信息"同步定位到包含该标题的 chunk
function selectHeading(item: TocItem) {
  activeHeading.value = item.id
  nextTick(() => {
    document.getElementById(item.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
  const hit = chunks.value.find((c) => c.content && c.content.includes(item.text.slice(0, 12)))
  if (hit) selected.value = hit
}

async function load() {
  loading.value = true
  try {
    const [docRes, chunkRes] = await Promise.all([
      documentApi.detail(kbId.value, docId.value),
      documentApi.chunks(kbId.value, docId.value, { pageSize: 200 }),
    ])
    doc.value = docRes
    // 用后端真实分块总数修正"分段数"（mapDoc 默认填 0）
    doc.value.chunkCount = chunkRes.total
    chunks.value = chunkRes.list
    const targetId = Number(route.query.chunkId)
    selected.value = targetId ? chunks.value.find(chunk => chunk.chunkId === targetId) || null : chunks.value[0] || null
    if (targetId && selected.value?.chunkId === targetId) {
      await nextTick()
      document.getElementById('source-chunk')?.scrollIntoView({ block: 'center' })
    }
  } finally {
    loading.value = false
    await nextTick()
    observeToc()
  }
}

onMounted(load)
</script>

<template>
  <div class="page-shell" v-loading="loading">
    <div class="mb-5 flex items-center gap-2">
      <button class="icon-btn" type="button" aria-label="返回" @click="router.push(`/knowledge/${kbId}/documents`)">
        <el-icon><ArrowLeft /></el-icon>
      </button>
      <h2 class="page-title flex min-w-0 items-center gap-2">
        <el-icon class="shrink-0 text-brand-500"><Collection /></el-icon>
        <span class="truncate">{{ doc?.title || '文档详情' }}</span>
      </h2>
    </div>

    <IngestionStatus v-if="doc" :doc="doc" :busy="retrying" @retry="retry" />

    <div class="grid grid-cols-1 gap-5 xl:grid-cols-[200px_minmax(0,1fr)_300px]">
      <aside class="liquid-card glow-card rounded-2xl p-3" @pointermove="glow.onMove" @pointerleave="glow.onLeave">
        <p class="mb-2 px-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-400">
          文档目录 · {{ toc.length }}
        </p>
        <div v-if="toc.length" class="max-h-[70vh] space-y-0.5 overflow-y-auto">
          <button
            v-for="h in toc"
            :key="h.id"
            class="toc-glass block w-full truncate rounded-lg px-2 py-1.5 text-left text-[12px] text-ink-700"
            :class="{ 'is-active': activeHeading === h.id }"
            :style="{ paddingLeft: 0.5 + (h.level - 1) * 0.75 + 'rem' }"
            @click="selectHeading(h)"
          >
            {{ h.text }}
          </button>
        </div>
        <p v-else class="px-1 py-4 text-center text-xs text-ink-300">该文档无标题，暂无法生成目录</p>
      </aside>

      <div class="doc-preview-wrap">
        <DocumentPreview :doc="doc" :loading="loading" :html="mergedHtml" />
      </div>

      <aside id="source-chunk" class="liquid-card glow-card rounded-2xl p-4" @pointermove="glow.onMove" @pointerleave="glow.onLeave">
        <template v-if="selected">
          <div class="mb-3 flex items-center">
            <p class="text-sm font-semibold tracking-tight text-ink-800">知识块信息</p>
          </div>
          <div class="mb-3 flex items-center justify-between text-xs">
            <span class="flex items-center gap-2 text-ink-400">
              <i
                class="pipeline__dot"
                :style="{ color: selected.embeddingStatus === 1 ? '#10b981' : selected.embeddingStatus === 2 ? '#fb7185' : '#00c8ff' }"
                :class="{ 'animate-pulse': selected.embeddingStatus === 0 }"
              />
              Embedding 状态
            </span>
            <el-tag size="small" :type="embedTag(selected.embeddingStatus)" effect="light">
              {{ EMBEDDING_STATUS_LABEL[selected.embeddingStatus] }}
            </el-tag>
          </div>
          <p class="mb-1 text-xs font-medium text-ink-500">分块正文</p>
          <div class="max-h-[48vh] overflow-y-auto whitespace-pre-wrap rounded-lg border border-ink-100 bg-ink-50/60 p-3 text-[13px] leading-relaxed text-ink-700">
            {{ selected.content }}
          </div>
        </template>
        <p v-else class="py-10 text-center text-xs text-ink-300">{{ route.query.chunkId ? '原文分块已变化，可查看当前文档内容' : '选择左侧目录查看知识块' }}</p>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.doc-preview-wrap {
  min-width: 0;
  animation: content-in 520ms cubic-bezier(0.16, 1, 0.3, 1) both;
}
@keyframes content-in {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}
.doc-preview-wrap :deep(.markdown-body h1),
.doc-preview-wrap :deep(.markdown-body h2) {
  text-shadow: 0 0 20px rgba(102, 85, 255, 0.18);
}
.doc-preview-wrap :deep(.markdown-body p) {
  animation: text-fade 420ms ease both;
}
@keyframes text-fade {
  from { opacity: 0.55; }
  to { opacity: 1; }
}
.doc-preview-wrap :deep(.el-descriptions) {
  border-color: rgba(128, 158, 255, 0.18) !important;
}
.doc-preview-wrap :deep(.el-descriptions__label),
.doc-preview-wrap :deep(.el-descriptions__content) {
  background: rgba(9, 19, 48, 0.4) !important;
  color: #b9c6e8 !important;
}
</style>
