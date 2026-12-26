<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Document, Refresh, ChatDotRound, CopyDocument } from '@element-plus/icons-vue'
import { useKnowledgeStore } from '@/stores/knowledge'
import { usePointerGlow } from '@/hooks/usePointerGlow'
import { renderAnswer, renderMarkdown } from '@/utils/markdown'
import { formatDate } from '@/utils/format'
import { buildAgentTrace, traceQuery, traceSeconds } from '@/utils/agentTrace'
import { ElMessage } from 'element-plus'
import type { RagSource, RunEvent, RunStatus, RunUsage, WebDirectoryEntry } from '@/types'

const props = defineProps<{
  query: string
  answer: string
  sources: RagSource[]
  webDirectory: WebDirectoryEntry[]
  loading: boolean
  error: string
  generatedAt: string
  runId: string
  status: RunStatus | null
  stopReason: string
  explorationStopReason: string
  events: RunEvent[]
  usage: RunUsage | null
  readOnly?: boolean
}>()
const emit = defineEmits<{ (e: 'regenerate'): void; (e: 'cancel'): void }>()
const knowledge = useKnowledgeStore()
const glow = usePointerGlow()
const selected = ref<RagSource | null>(null)
const previewSegments = computed(() => selected.value?.sourceType === 'knowledge_base'
  ? selected.value.segments.map(segment => ({ ...segment, html: renderMarkdown(segment.content) }))
  : [])
const fullTrace = ref(false)
const inspectedStepKey = ref<number | null>(null)
watch(() => props.runId, () => {
  selected.value = null
  fullTrace.value = false
  inspectedStepKey.value = null
})
watch(() => props.answer, (answer) => { if (!answer) selected.value = null })
const answerHtml = computed(() => renderAnswer(props.answer, props.runId, props.sources.map(s => s.citationId)))
const answerTitle = computed(() => props.query.replace(/[？?]+$/g, '').trim() || '根据资料生成的回答')
const generatedLabel = computed(() => props.generatedAt ? formatDate(props.generatedAt, true) : '')
const labels: Record<RunStatus, string> = {
  running: '正在处理', completed: '回答完成', insufficient: '资料不足',
  budget_exhausted: '已达到执行上限', usage_unknown: '实际用量未知，已停止',
  tool_failed: '工具调用失败', model_failed: '模型调用失败', invalid_answer: '回答未通过格式或证据检查',
  internal_error: '服务内部错误', timeout: '执行超时', cancelled: '已取消',
}
const reasons: Record<string, string> = {
  model_call_limit: '已达到模型调用次数上限', tool_call_limit: '已达到工具调用次数上限',
  token_budget: '本次剩余 Token 额度不足', input_budget: '完整请求已达到输入 Token 上限',
  no_new_evidence: '连续查找未获得新资料', evidence_complete: '已选定回答依据', evidence_insufficient: '取证结束，说明缺失资料',
  evidence_not_requested: '模型未按要求调用取证工具，本次执行已停止',
  usage_unknown: '服务未返回完整用量，本次执行已停止',
  actual_usage_exceeded: '服务报告的实际用量超出执行上限',
  output_limit: '回答超出输出长度上限', repeated_call: '重复查询未取得新资料',
  insufficient_material: '现有资料不足以完整回答', user_cancelled: '已停止本次提问',
  unsupported_code: '命令或代码无法在该条目的正文摘录中定位，未发布答案',
  web_read_failed: '部分网页读取失败，依据已有资料生成回答',
  evidence_selection_mismatch: '最终回答与已选证据状态不一致，未发布答案',
  invalid_citation_or_format: '回答的引用或格式不符合要求，未发布答案',
  internal_error: '服务内部处理失败，本次提问已停止',
  invalid_evidence_id: '回答选择了本次证据目录中不存在的编号，未发布答案',
  duplicate_evidence_id: '回答重复选择同一证据编号，未发布答案',
  code_evidence_not_selected: '代码未关联到该条回答所选的证据，未发布答案',
  code_evidence_required: '所选证据不是代码，未发布答案',
  invalid_code_evidence: '代码证据格式无效，未发布答案',
  empty_code_evidence: '代码证据没有正文，未发布答案',
}
const statusLabel = computed(() => props.status ? labels[props.status] : '')
const noticeType = computed(() => props.status === 'cancelled' ? 'info' :
  ['insufficient', 'budget_exhausted'].includes(props.status || '') ? 'warning' : 'error')
const toolLabels: Record<string, string> = {
  knowledge_base_search: '正在查知识库', web_search: '正在搜索网页', web_read: '正在读取网页', web_find: '正在定位网页内容', finish_research: '正在确认回答依据',
}
function eventLabel(event: RunEvent): string {
  if (event.kind === 'run_started') return '开始处理问题'
  if (event.kind === 'budget_planned') return '已规划本次执行预算'
  if (event.kind === 'knowledge_review_started') return '第 ' + event.data.call + ' 轮证据审查'
  if (event.kind === 'knowledge_reviewed') return event.data.decision === 'search' ? '已核对补查缺口'
    : event.data.decision === 'repeated_call' ? '发现重复补查'
      : event.data.decision === 'answered' ? '审查完成，依据齐全' : '审查完成，仍缺资料'
  if (event.kind === 'model_started') return event.data.final ? '正在整理最终回答'
    : event.data.knowledge_review ? '正在审查知识库证据' : '正在判断下一步'
  if (event.kind === 'evidence_catalog_prepared') return '已整理证据目录'
  if (event.kind === 'evidence_sources_verified') return '已核验证据来源'
  if (event.kind === 'tool_started') return toolLabels[String(event.data.tool)] || '正在读取资料'
  if (event.kind === 'tool_rejected') return event.data.reason === 'repeated_call' ? '已拒绝重复工具调用' : '剩余额度不足，停止检索'
  if (event.kind === 'web_directory_updated') return '已更新可用网页目录'
  if (event.kind === 'tool_finished' && event.data.selection) return '已选定回答依据'
  if (event.kind === 'tool_finished') return event.data.status === 'empty' ? '本次查找未取得资料' :
    ['error', 'partial'].includes(String(event.data.status)) ? '资料获取失败' : '已取得 ' + event.data.source_count + ' 份资料'
  if (event.kind === 'exploration_stopped') return '停止取证：' + (reasons[String(event.data.reason)] || String(event.data.reason))
  if (event.kind === 'materials_limited') return '该正文窗口无法在可用空间内完整保留'
  if (event.kind === 'materials_rejected') return '停止接收资料：' + (reasons[String(event.data.reason)] || String(event.data.reason))
  if (event.kind === 'sources_updated') return '已准备回答依据'
  if (event.kind === 'answer_check_started') return '正在检查回答引用'
  if (event.kind === 'run_finished') return labels[event.data.status as RunStatus]
  return ''
}
const steps = computed(() => props.events.filter(event => eventLabel(event)))

/** 时间线状态完全由后端真实事件与终态推导，不生成任何虚拟步骤。
 *  exploration_stopped / materials_rejected 只是取证过程中的正常停止信号，
 *  运行仍可进入最终回答，不能无条件标成失败。 */
const failedStatuses: RunStatus[] = [
  'tool_failed', 'model_failed', 'internal_error', 'invalid_answer',
  'timeout', 'cancelled', 'usage_unknown', 'budget_exhausted',
]
function eventFailed(event: RunEvent): boolean {
  if (event.kind === 'tool_finished') {
    return event.data.status === 'error' && Array.isArray(event.data.errors) && event.data.errors.length > 0
  }
  if (event.kind === 'tool_rejected') return true
  if (event.kind === 'run_finished') return failedStatuses.includes(event.data.status as RunStatus)
  return false
}
const trace = computed(() => buildAgentTrace(props.events, {
  loading: props.loading,
  resultLabel: props.error ? '连接失败' : props.status === 'running' ? '' : statusLabel.value,
  failed: Boolean(props.error || (props.status && failedStatuses.includes(props.status))),
  sourceCount: props.sources.length,
}))

const agentSteps = computed(() => steps.value.map((event, i) => {
  const isLast = i === steps.value.length - 1
  const status = eventFailed(event)
    || (!props.loading && isLast && props.status && failedStatuses.includes(props.status))
    ? 'failed'
    : (isLast && props.loading) ? 'current' : 'done'
  const call = trace.value.calls.get(String(event.data.call_id))
  const query = event.kind === 'tool_started' ? traceQuery(event) : ''
  const duration = event.kind === 'tool_finished' && call
    ? '耗时 ' + traceSeconds(event.elapsed_ms - call.started.elapsed_ms) : ''
  const sentCount = event.kind === 'tool_finished' ? call?.sentCount : undefined
  const sent = sentCount === undefined ? '' : '新增送模 ' + sentCount + ' 份'
  return {
    key: event.sequence,
    time: (event.elapsed_ms / 1000).toFixed(1) + 's',
    label: eventLabel(event),
    status,
    detail: [query, duration, sent].filter(Boolean).join(' · '),
  }
}))
const visibleSteps = computed(() => fullTrace.value ? agentSteps.value : trace.value.phases.map(phase => ({
  key: phase.key,
  time: phase.elapsedMs === undefined ? '' : (phase.elapsedMs / 1000).toFixed(1) + 's',
  label: [phase.label, phase.detail].filter(Boolean).join(' · '),
  status: phase.status,
  detail: '',
})))
const inspectedStep = computed(() => agentSteps.value.find(step => step.key === inspectedStepKey.value))
function toggleTrace() {
  fullTrace.value = !fullTrace.value
  inspectedStepKey.value = null
}
const progressLabel = computed(() => steps.value.length ? eventLabel(steps.value[steps.value.length - 1]) : '正在连接')
function titleOf(source: RagSource) {
  return source.sourceType === 'knowledge_base' ? source.documentFilename : source.title
}
function descriptionOf(source: RagSource) {
  if (source.sourceType === 'knowledge_base') return '来自' + (knowledge.getKbName(source.kbId) || '知识库')
  return source.sourceType === 'web_search_summary' ? '网页搜索摘要' : '网页正文'
}
function clickCitation(event: MouseEvent) {
  const link = (event.target as HTMLElement).closest<HTMLAnchorElement>('a[data-citation-id]')
  if (!link) return
  event.preventDefault()
  selected.value = props.sources.find(source => source.citationId === Number(link.dataset.citationId)) || null
}
async function copyAnswer() {
  if (!props.answer.trim()) return
  try { await navigator.clipboard.writeText(props.answer); ElMessage.success('已复制回答') }
  catch { ElMessage.error('复制失败') }
}
</script>

<template>
  <section class="qa-card" @pointermove="glow.onMove" @pointerleave="glow.onLeave">
    <header class="qa-card__head">
      <span class="qa-card__mark"><el-icon><ChatDotRound /></el-icon></span>
      <div class="min-w-0 flex-1">
        <h2 class="qa-card__title">{{ answerTitle }}</h2>
        <p class="qa-card__status" role="status" aria-live="polite">
          {{ loading ? (answer ? '正在生成回答' : progressLabel) : error ? '连接失败' : statusLabel }}
          <span v-if="loading" class="status-dots"><i /><i /><i /></span>
        </p>
      </div>
      <div class="qa-card__tools">
        <el-button v-if="loading" size="small" :disabled="status !== 'running'" @click="emit('cancel')">停止</el-button>
        <button class="icon-btn" type="button" :disabled="loading || !answer" aria-label="复制回答" @click="copyAnswer">
          <el-icon><CopyDocument /></el-icon>
        </button>
        <button v-if="!readOnly" class="icon-btn" type="button" :disabled="loading" aria-label="重新生成" @click="emit('regenerate')">
          <el-icon><Refresh /></el-icon>
        </button>
        <time v-if="generatedLabel" class="qa-card__time">{{ generatedLabel }}</time>
      </div>
    </header>
    <div class="qa-card__body">
      <section v-if="events.length" class="agent-panel" :class="{ 'is-complete': !loading && status === 'completed' }" :aria-busy="loading">
        <div class="agent-panel__head">
          <span class="agent-badge agent-badge--small">
            <el-icon><ChatDotRound /></el-icon>
            <i class="agent-badge__ring" />
            <span class="ai-orbit" aria-hidden="true"><i /><i /><i /></span>
          </span>
          <div class="min-w-0">
            <p class="agent-panel__title">Agent 执行轨迹 <span>{{ visibleSteps.length }} 步</span></p>
            <p class="agent-panel__status">{{ loading ? progressLabel : statusLabel }}</p>
          </div>
          <div class="agent-panel__actions">
            <span v-if="loading" class="status-dots"><i /><i /><i /></span>
            <button v-if="steps.length > trace.phases.length" type="button" class="agent-panel__toggle"
              :aria-expanded="fullTrace" @click="toggleTrace">
              {{ fullTrace ? '收起完整轨迹' : '查看完整轨迹' }}
            </button>
          </div>
        </div>
        <div :key="fullTrace ? 'expanded' : 'condensed'" class="agent-timeline-scroll">
          <ol class="agent-timeline" :class="{ 'agent-timeline--condensed': !fullTrace }"
            :style="fullTrace ? undefined : { '--agent-step-count': visibleSteps.length }">
            <li v-for="step in visibleSteps" :key="step.key" class="agent-step"
              :class="'is-' + step.status" :aria-current="step.status === 'current' ? 'step' : undefined">
              <span class="agent-step__time">{{ step.time }}</span>
              <button v-if="typeof step.key === 'number' && step.detail" type="button" class="agent-step__button"
                :title="step.detail" :aria-pressed="inspectedStepKey === step.key"
                @click="inspectedStepKey = step.key">{{ step.label }}</button>
              <span v-else :title="step.label">{{ step.label }}</span>
            </li>
          </ol>
        </div>
        <ol v-if="trace.decisions.length" class="review-log" aria-label="证据审查记录">
          <li v-for="item in trace.decisions" :key="item.call">
            <span class="review-log__round">第 {{ item.call }} 轮</span>
            <div><strong>{{ item.title }}</strong><span>{{ item.detail }}</span></div>
          </li>
        </ol>
        <p v-if="fullTrace && inspectedStep" class="agent-panel__detail">{{ inspectedStep.detail }}</p>
      </section>
      <details v-if="webDirectory.length" class="web-dir mb-3 text-xs text-ink-500">
        <summary class="cursor-pointer">发现的网页 · {{ webDirectory.length }} 个</summary>
        <p class="mt-2">网页目录供选择，实际回答依据见引用资料。</p>
        <ul class="mt-2 space-y-1">
          <li v-for="entry in webDirectory" :key="entry.source_id">
            <a :href="entry.url" target="_blank" rel="noopener noreferrer" class="underline">{{ entry.title || entry.url }}</a>
            <span> · {{ entry.read ? '已读取正文' : '尚未读取正文' }}</span>
          </li>
        </ul>
      </details>
      <el-alert v-if="error" :title="error" type="error" :closable="false" class="mb-3" />
      <el-alert v-else-if="!loading && status && status !== 'completed'" :title="statusLabel"
        :description="reasons[stopReason] || '本次执行已结束，可重新提问。'" :type="noticeType" :closable="false" class="mb-3" />
      <div v-if="loading && !answer" class="space-y-3 py-2">
        <p class="text-xs text-ink-400">正在生成并核验回答</p>
        <div class="skeleton h-4 w-3/4" /><div class="skeleton h-4 w-full" />
      </div>
      <p v-if="!loading && explorationStopReason" class="mb-2 text-xs text-ink-500">停止取证：{{ reasons[explorationStopReason] || explorationStopReason }}</p>
      <div v-if="answer" class="rag-answer" @click="clickCitation" v-html="answerHtml" />
      <p v-if="usage" class="mt-3 text-xs text-ink-400">
        模型 {{ usage.model_calls }} 次 · 工具 {{ usage.tool_calls }} 次 ·
        已结算用量 {{ usage.settled_tokens }} tokens
        <span v-if="usage.actual_total_tokens === null"> · 总用量未知</span>
        <span v-if="usage.unreported_model_calls"> · {{ usage.unreported_model_calls }} 次调用用量未返回</span>
      </p>
      <p v-if="runId" class="mt-1 break-all text-xs text-ink-400">运行编号：{{ runId }}</p>
    </div>
    <footer v-if="sources.length" class="qa-card__sources">
      <button v-for="source in sources" :id="'source-' + runId + '-' + source.citationId" :key="source.citationId"
        class="qa-source" type="button" @click="selected = source">
        <el-icon class="text-brand-500"><Document /></el-icon>
        <span><b>[来源 {{ source.citationId }}] {{ titleOf(source) }}</b><small>{{ descriptionOf(source) }}</small></span>
      </button>
    </footer>
    <el-dialog :model-value="!!selected" title="回答依据 · 本次实际使用的片段" width="min(720px, 92vw)" @close="selected = null">
      <template v-if="selected">
        <p class="mb-2 font-medium">[来源 {{ selected.citationId }}] {{ titleOf(selected) }}</p>
        <p class="mb-2 text-xs text-ink-500">{{ descriptionOf(selected) }}<span v-if="selected.truncated"> · 片段已截断</span></p>
        <template v-if="selected.sourceType === 'knowledge_base'">
          <p class="mb-2 text-xs text-ink-500">文档时间：{{ selected.documentUpdatedAt || '未提供' }}</p>
          <div class="max-h-[55vh] space-y-3 overflow-y-auto">
            <section
              v-for="segment in previewSegments"
              :key="`${segment.chunk_id}:${segment.start}:${segment.end}`"
              class="min-w-0 rounded-lg border border-ink-100 p-3"
            >
              <div class="mb-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <p class="text-xs text-ink-500">分块 {{ segment.position }} · 字符 {{ segment.start }}–{{ segment.end }}</p>
                <RouterLink
                  :to="{
                    name: 'doc-detail',
                    params: { kbId: selected.kbId, docId: selected.documentId },
                    query: { chunkId: segment.chunk_id },
                  }"
                  class="text-sm font-medium text-brand-600 underline underline-offset-2"
                  :aria-label="`在新标签页打开分块 ${segment.position} 的原文`"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  打开原文分块
                </RouterLink>
              </div>
              <div class="markdown-body overflow-x-auto" v-html="segment.html" />
            </section>
          </div>
        </template>
        <template v-else>
          <p class="mb-2 text-xs text-ink-500">获取时间：{{ formatDate(selected.fetchedAt, true) }}</p>
          <pre class="max-h-80 overflow-auto whitespace-pre-wrap text-sm leading-relaxed">{{ selected.content }}</pre>
          <a v-if="/^https?:\/\//i.test(selected.url)" class="mt-3 inline-block break-all text-brand-500 underline"
            :href="selected.url" target="_blank" rel="noopener noreferrer">{{ selected.url }}</a>
        </template>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.qa-card {
  overflow: hidden;
  border-radius: 20px;
}
.qa-card__head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 20px 22px 0;
}
.qa-card__mark {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 13px;
  color: #fff;
  background: linear-gradient(145deg, #8b7dff, #6655ff);
  box-shadow: 0 10px 26px rgba(102, 85, 255, 0.38);
  font-size: 19px;
}
.qa-card__title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #f1f5ff;
  line-height: 1.4;
}
.qa-card__status {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 4px;
  font-size: 12px;
  color: #94a3b8;
}
.qa-card__tools {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 4px;
  margin-left: auto;
}
.qa-card__time {
  margin-left: 6px;
  font-size: 12px;
  color: #6f80a8;
  white-space: nowrap;
}
.qa-card__body {
  padding: 16px 22px 10px;
}
.qa-card__sources {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 22px 20px;
  border-top: 1px solid rgba(128, 158, 255, 0.12);
}
.qa-source {
  display: inline-flex;
  max-width: 280px;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border: 1px solid rgba(128, 158, 255, 0.18);
  border-radius: 12px;
  background: rgba(120, 145, 255, 0.06);
  color: #a99bff;
  text-align: left;
  cursor: pointer;
  transition: all 220ms ease;
}
.qa-source:hover {
  border-color: rgba(150, 170, 255, 0.5);
  background: rgba(102, 85, 255, 0.16);
  box-shadow: 0 0 20px rgba(102, 85, 255, 0.2);
  transform: translateY(-2px);
}
.qa-source span { display: flex; min-width: 0; flex-direction: column; }
.qa-source b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 650;
  color: #dce5ff;
}
.qa-source small { font-size: 11px; color: #7d8cad; }

/* Agent 轨迹面板 */
.agent-panel {
  position: relative;
  margin-bottom: 14px;
  padding: 14px 16px 12px;
  border: 1px solid rgba(128, 158, 255, 0.18);
  border-radius: 16px;
  background:
    radial-gradient(ellipse 80% 100% at 0% 0%, rgba(102, 85, 255, 0.1), transparent 60%),
    rgba(9, 19, 48, 0.5);
}
.agent-panel__head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.agent-panel__title {
  margin: 0;
  font-size: 13px;
  font-weight: 650;
  color: #e6ecff;
}
.agent-panel__title span {
  margin-left: 6px;
  font-size: 11px;
  font-weight: 500;
  color: #7ca8ff;
}
.agent-panel__status {
  margin: 2px 0 0;
  font-size: 11px;
  color: #94a3b8;
}
.agent-badge--small {
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 11px;
  font-size: 16px;
}
.agent-badge__ring {
  position: absolute;
  inset: -5px;
  border-radius: 15px;
  border: 1px solid rgba(0, 200, 255, 0.35);
  animation: ring-spin 8s linear infinite;
}
@keyframes ring-spin {
  to { transform: rotate(360deg); }
}
.agent-timeline--condensed {
  --agent-step-width: 120px;
  width: 100%;
  min-width: calc(2 * var(--agent-timeline-gutter) + var(--agent-step-count) * var(--agent-step-width));
}
.agent-timeline--condensed::before {
  inset-inline: calc(var(--agent-timeline-gutter) + (100% - 2 * var(--agent-timeline-gutter)) / max(1, var(--agent-step-count)) / 2);
}
.agent-timeline--condensed .agent-step {
  flex-grow: 1;
  padding-inline: 8px;
}
.review-log {
  margin: 8px 0 0;
  padding: 8px 0 0;
  border-top: 1px solid rgba(130, 150, 210, 0.2);
  list-style: none;
  font-size: 12px;
  line-height: 1.6;
}
.review-log li { display: flex; gap: 12px; padding-block: 3px; }
.review-log__round { flex-shrink: 0; color: var(--text-3); }
.review-log div { min-width: 0; overflow-wrap: anywhere; }
.review-log strong { font-weight: 600; margin-inline-end: 10px; }
.review-log div span { color: var(--text-3); }
.agent-panel__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-inline-start: auto;
}
.agent-panel__toggle,
.agent-panel__detail {
  color: var(--text-3);
  font-size: 11px;
}
.agent-panel__toggle { cursor: pointer; }
.agent-panel__toggle:hover,
.agent-step__button:hover { text-decoration: underline; }
.agent-step__button { color: inherit; }
.agent-panel__detail {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
}
.web-dir :deep(summary) { color: #94a3b8; }
.web-dir :deep(a) { color: #7ca8ff; }

.rag-answer {
  font-size: 14px;
  line-height: 1.8;
  color: #c3d0f2;
}
.rag-answer :deep(ul) { list-style: disc; padding-left: 1.25rem; margin: 0.25rem 0; }
.rag-answer :deep(ol) { list-style: decimal; padding-left: 1.25rem; margin: 0.25rem 0; }
.rag-answer :deep(li) { margin: 0.2rem 0; }
.rag-answer :deep(p) { margin: 0.5rem 0; }
.rag-answer :deep(code) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: #9fe8ff;
}
.rag-answer :deep(:not(pre) > code) {
  background: rgba(12, 24, 60, 0.8);
  border: 1px solid rgba(128, 158, 255, 0.16);
  border-radius: 5px;
  padding: 0.05rem 0.35rem;
  font-size: 0.85em;
}
.rag-answer :deep(pre) {
  max-width: 100%;
  margin: 0.75rem 0;
  padding: 0.75rem 0.9rem;
  overflow-x: auto;
  background: rgba(12, 24, 60, 0.8);
  border: 1px solid rgba(128, 158, 255, 0.16);
  border-radius: 8px;
  font-size: 0.8125rem;
  line-height: 1.45;
}
.rag-answer :deep(pre code) { font-size: inherit; }
.rag-answer :deep(.answer-code-comment) { color: #b1c0e1; }
.rag-answer :deep(.answer-code-comment-marker) { font-size: 0; }
.rag-answer :deep(strong) {
  font-weight: 650;
  color: #e6ecff;
  background: linear-gradient(180deg, transparent 68%, rgba(102, 85, 255, 0.22) 68%);
}
.rag-answer :deep(a) {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin: 0 2px;
  padding: 0 6px;
  border-radius: 6px;
  border: 1px solid rgba(102, 85, 255, 0.35);
  background: rgba(102, 85, 255, 0.14);
  color: #b9a6ff;
  font-size: 0.9em;
  font-weight: 600;
  text-decoration: none;
  transition: all 200ms ease;
}
.rag-answer :deep(a:hover) {
  color: #fff;
  background: rgba(102, 85, 255, 0.32);
  box-shadow: 0 0 16px rgba(102, 85, 255, 0.3);
}
@media (max-width: 640px) {
  .qa-card__time { display: none; }
}
</style>
