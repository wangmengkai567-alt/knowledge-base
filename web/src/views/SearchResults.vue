<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChatDotRound, FolderOpened, Grid, List } from '@element-plus/icons-vue'
import { useSearch } from '@/hooks/useSearch'
import { useKnowledgeStore } from '@/stores/knowledge'
import { useQuestionHandoffStore } from '@/stores/questionHandoff'
import AiMascot from '@/components/Visual/AiMascot.vue'
import FilterPanel from '@/components/Search/FilterPanel.vue'
import SearchBox from '@/components/Search/SearchBox.vue'
import SearchResult from '@/components/Search/SearchResult.vue'
import SummaryPanel from '@/components/Search/SummaryPanel.vue'
import Pagination from '@/components/Common/Pagination.vue'
import Loading from '@/components/Common/Loading.vue'
import EmptyState from '@/components/Common/EmptyState.vue'
import { paginateSlice } from '@/utils/format'
import type { QuestionRequest } from '@/types'

defineOptions({ name: 'SearchResults' })

const route = useRoute()
const router = useRouter()
const knowledge = useKnowledgeStore()
const handoff = useQuestionHandoffStore()
const { loading, restoring, restoreError, viewingSaved, submitted, allHits, answer, answerPreview, sources, webDirectory, error, generatedAt, runId, status,
  stopReason, explorationStopReason, events, usage, cancel, filters, sort, page, pageSize, run, restore, clear,
  setPage, changeSize } = useSearch()

const draftQuery = ref('')
const draftKbIds = ref<number[]>([])
const draftAllowWeb = ref(false)
const draftRerank = ref<boolean | null>(null)
const docScope = ref<'all' | 'related'>('related')
const viewMode = ref<'list' | 'grid'>('list')

onMounted(() => {
  if (!knowledge.kbs.length) void knowledge.load()
})

async function ask(question: QuestionRequest, submittedAt = performance.now()) {
  const currentQuery = route.query
  const completedRunId = await run(question, submittedAt)
  if (completedRunId && route.name === 'search' && route.query === currentQuery && runId.value === completedRunId) {
    await router.replace({ name: 'search', query: { runId: completedRunId } })
  }
}

watch(() => route.query, async (params) => {
  if (route.name !== 'search') return
  const query = typeof params.q === 'string' ? params.q.trim() : ''
  const savedRunId = typeof params.runId === 'string' ? params.runId : ''
  const request = handoff.take()

  if (savedRunId && runId.value === savedRunId && status.value === 'completed' && !loading.value) return

  draftQuery.value = query
  draftKbIds.value = typeof params.kbIds === 'string' ? params.kbIds.split(',').map(Number) : []
  draftAllowWeb.value = false
  draftRerank.value = null

  if (savedRunId) {
    const question = await restore(savedRunId)
    if (question && route.query === params && viewingSaved.value &&
        draftQuery.value === query && !draftKbIds.value.length && !draftAllowWeb.value) {
      draftQuery.value = question.query
      draftKbIds.value = [...question.kbIds]
      if (draftRerank.value === null && question.rerank !== undefined) draftRerank.value = question.rerank
    }
    return
  }

  if (viewingSaved.value || restoring.value || restoreError.value) clear()
  if (request?.question.query === query) {
    draftKbIds.value = [...request.question.kbIds]
    draftAllowWeb.value = request.question.allowWeb
    draftRerank.value = request.question.rerank ?? null
    void ask(request.question, request.submittedAt)
  }
}, { immediate: true })

function regenerate() {
  if (submitted.value && !viewingSaved.value) void ask(submitted.value)
}

watch(docScope, () => setPage(1))

const relatedIds = computed(() => new Set(
  sources.value.flatMap(source => source.sourceType === 'knowledge_base' ? [source.documentId] : []),
))
const scopedList = computed(() => docScope.value === 'related'
  ? allHits.value.filter(hit => relatedIds.value.has(hit.docId))
  : allHits.value)
const scopedTotal = computed(() => scopedList.value.length)
const scopedHits = computed(() => paginateSlice(scopedList.value, page.value, pageSize.value))

watch(relatedIds, () => {
  if (docScope.value === 'related') setPage(1)
})

const emptyMessage = computed(() => {
  if (error.value) return '请稍后重试，或调整问答范围后重新提问。'
  if (filters.fileTypes.length || filters.timeRange) return '请调整文件类型或更新时间筛选。'
  if (docScope.value === 'related') return '可切换至「全部命中文档」查看检索结果。'
  return '可以换个关键词或调整问答范围后重新提问。'
})
</script>

<template>
  <div class="page-shell qa-page">
    <div class="qa-page__head">
      <div class="qa-page__title">
        <span class="qa-page__mark">
          <el-icon><ChatDotRound /></el-icon>
          <span class="ai-orbit" aria-hidden="true"><i /><i /><i /></span>
        </span>
        <div>
          <h1>智能问答</h1>
          <p>查找知识库资料，也可允许联网补充答案</p>
        </div>
      </div>
      <div class="qa-page__agent">
        <AiMascot />
        <span class="qa-page__agent-tag">
          <i />
          AI Agent
          <small>{{ loading ? '正在执行并分析…' : '已就绪，可发起提问' }}</small>
        </span>
      </div>
    </div>

    <SearchBox
      v-model="draftQuery"
      v-model:kb-ids="draftKbIds"
      v-model:allow-web="draftAllowWeb"
      v-model:rerank="draftRerank"
      :submit-label="viewingSaved ? '重新提问' : '提问'"
      @submit="ask"
    />

    <p v-if="restoring" class="mt-4 text-sm text-ink-500" role="status">正在读取原答案…</p>
    <el-alert v-else-if="restoreError" class="mt-4" :title="restoreError" type="warning" :closable="false" />

    <div v-if="submitted" class="qa-page__stack mt-4">
      <p v-if="viewingSaved" class="text-xs font-medium text-ink-500">历史回答</p>
      <dl class="flex flex-wrap gap-x-5 gap-y-1 rounded-xl border border-[var(--line)] bg-[rgba(14,28,68,0.5)] px-4 py-3 text-sm backdrop-blur-xl">
        <div class="min-w-0">
          <dt class="inline font-medium text-ink-700">本次检索范围</dt>
          <dd class="ml-2 inline break-words text-ink-600">{{ (viewingSaved ? submitted.kbIds.map(knowledge.getKbName) : submitted.kbNames).join('、') }}</dd>
        </div>
        <div>
          <dt class="inline font-medium text-ink-700">联网权限</dt>
          <dd class="ml-2 inline text-ink-600">{{ submitted.allowWeb ? '已允许' : '未允许' }}</dd>
        </div>
        <div v-if="submitted.rerank !== undefined">
          <dt class="inline font-medium text-ink-700">重排</dt>
          <dd class="ml-2 inline text-ink-600">{{ submitted.rerank ? '已开启' : '已关闭' }}</dd>
        </div>
      </dl>
      <SummaryPanel
        :query="submitted.query"
        :answer="answer || answerPreview"
        :sources="sources"
        :web-directory="webDirectory"
        :loading="loading"
        :error="error"
        :generated-at="generatedAt"
        :run-id="runId"
        :status="status"
        :stop-reason="stopReason"
        :exploration-stop-reason="explorationStopReason"
        :events="events"
        :usage="usage"
        :read-only="viewingSaved"
        @cancel="cancel"
        @regenerate="regenerate"
      />

      <section class="related-panel">
        <div class="related-head">
          <p>
            <el-icon class="related-head__icon"><FolderOpened /></el-icon>
            相关文档 <b>{{ scopedTotal }}</b> 份
          </p>
          <div class="view-toggle" role="group" aria-label="视图切换">
            <button type="button" :class="{ 'is-active': viewMode === 'list' }" @click="viewMode = 'list'">
              <el-icon><List /></el-icon>
              列表
            </button>
            <button type="button" :class="{ 'is-active': viewMode === 'grid' }" @click="viewMode = 'grid'">
              <el-icon><Grid /></el-icon>
              网格
            </button>
          </div>
        </div>

        <FilterPanel
          v-model:file-types="filters.fileTypes"
          v-model:time-range="filters.timeRange"
          v-model:sort="sort"
          v-model:doc-scope="docScope"
        />
        <Loading v-if="loading" :rows="4" />
        <EmptyState
          v-else-if="!scopedHits.length"
          :title="error ? '检索失败' : docScope === 'related' ? '暂无关联文档' : '未找到相关资料'"
          :description="emptyMessage"
        />
        <transition-group v-else name="result" tag="div" class="related-list" :class="{ 'is-grid': viewMode === 'grid' }">
          <SearchResult v-for="h in scopedHits" :key="h.docId" :hit="h" :query="submitted.query" :layout="viewMode" />
        </transition-group>
        <Pagination
          v-if="!loading && scopedHits.length"
          class="related-pager"
          unit="份"
          :total="scopedTotal"
          :page="page"
          :pageSize="pageSize"
          @update:page="setPage"
          @update:pageSize="changeSize"
        />
      </section>
    </div>
  </div>
</template>

<style scoped>
.qa-page__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
.qa-page__title { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.qa-page__mark {
  position: relative;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: 14px;
  color: #fff;
  background: linear-gradient(145deg, #8b7dff, #6655ff);
  box-shadow: 0 10px 28px rgba(102, 85, 255, 0.42);
  font-size: 21px;
}
.qa-page__mark::after {
  content: '';
  position: absolute;
  inset: -5px;
  border-radius: 18px;
  border: 1px solid rgba(0, 200, 255, 0.35);
  animation: ring-spin 10s linear infinite;
}
@keyframes ring-spin { to { transform: rotate(360deg); } }
.qa-page__head h1 {
  margin: 0;
  font-size: 22px;
  font-weight: 750;
  letter-spacing: -0.03em;
  color: #f1f5ff;
}
.qa-page__head p { margin: 4px 0 0; font-size: 13px; color: #94a3b8; }
.qa-page__agent {
  position: relative;
  display: flex;
  width: 230px;
  height: 82px;
  flex-shrink: 0;
  align-items: flex-end;
  justify-content: flex-end;
  pointer-events: none;
}
.qa-page__agent :deep(.ai-mascot) {
  position: absolute;
  right: -4px;
  top: -30px;
  width: 96px;
  height: 96px;
}
.qa-page__agent-tag {
  position: relative;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 2px;
  padding: 7px 11px;
  border: 1px solid rgba(140, 175, 255, 0.28);
  border-radius: 12px;
  background: rgba(11, 23, 64, 0.72);
  backdrop-filter: blur(14px);
  box-shadow: 0 10px 26px rgba(2, 6, 24, 0.4), inset 0 1px 0 rgba(190, 210, 255, 0.08);
  color: #e6ecff;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}
.qa-page__agent-tag i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #00c8ff;
  box-shadow: 0 0 10px rgba(0, 200, 255, 0.9);
  animation: pulse-dot 1.6s ease-in-out infinite;
}
.qa-page__agent-tag small { color: #94a3b8; font-size: 11px; font-weight: 500; white-space: nowrap; }
@media (max-width: 900px) { .qa-page__agent { display: none; } }
.qa-page__stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.qa-page__stack > * {
  animation: stack-in 480ms cubic-bezier(0.16, 1, 0.3, 1) both;
}
.qa-page__stack > *:nth-child(2) { animation-delay: 60ms; }
.qa-page__stack > *:nth-child(3) { animation-delay: 120ms; }
@keyframes stack-in {
  from { opacity: 0; transform: translateY(14px); }
  to { opacity: 1; transform: translateY(0); }
}
.related-panel {
  min-width: 0;
  padding: 18px 20px 12px;
  border-radius: 20px;
}
.related-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.related-head p {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 14px;
  color: #b9c6e8;
}
.related-head__icon { color: #7ca8ff; font-size: 16px; }
.related-head b { color: #f1f5ff; font-weight: 700; }
.view-toggle {
  display: inline-flex;
  gap: 6px;
}
.view-toggle button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid rgba(128, 158, 255, 0.2);
  border-radius: 10px;
  background: rgba(120, 145, 255, 0.06);
  padding: 6px 12px;
  font-size: 12px;
  color: #94a3b8;
  cursor: pointer;
  transition: all 200ms ease;
}
.view-toggle button:hover {
  color: #fff;
  border-color: rgba(150, 170, 255, 0.4);
}
.view-toggle button.is-active {
  color: #fff;
  background: linear-gradient(100deg, #6655ff, #00a8ff);
  border-color: transparent;
  font-weight: 650;
  box-shadow: 0 8px 18px rgba(102, 85, 255, 0.32);
}
.related-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.related-list.is-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}
.related-pager { margin-top: 4px; }
.result-enter-active,
.result-leave-active { transition: opacity 240ms ease, transform 240ms cubic-bezier(0.16, 1, 0.3, 1); }
.result-enter-from { opacity: 0; transform: translateY(10px); }
.result-leave-to { opacity: 0; transform: scale(0.98); }
.result-move { transition: transform 260ms ease; }
@media (min-width: 1024px) {
  .related-list.is-grid { grid-template-columns: 1fr 1fr; }
}
</style>
