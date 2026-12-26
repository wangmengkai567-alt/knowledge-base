import type { RunEvent } from '@/types'

type TraceStatus = 'done' | 'current' | 'failed'

interface TracePhase {
  key: string
  label: string
  detail: string
  elapsedMs?: number
  status: TraceStatus
}

interface ToolTrace {
  started: RunEvent
  finished?: RunEvent
  citationIds?: number[]
  sentCount?: number
}

interface KnowledgeReview {
  call: number
  started: RunEvent
  decision?: RunEvent
}

interface TraceOptions {
  loading: boolean
  resultLabel: string
  failed: boolean
  sourceCount: number
}

function citationIds(value: unknown): number[] {
  return Array.isArray(value) ? value.filter((id): id is number => typeof id === 'number' && id > 0) : []
}

export function traceSeconds(ms: number): string {
  return (ms / 1000).toFixed(1) + ' 秒'
}

export function traceQuery(event: RunEvent): string {
  if (typeof event.data.call_key !== 'string') return ''
  try {
    const key: unknown = JSON.parse(event.data.call_key)
    return Array.isArray(key) && typeof key[1] === 'string' ? key[1] : ''
  } catch {
    return ''
  }
}

function toolFailed(call: ToolTrace): boolean {
  return call.finished?.data.status === 'error' || call.finished?.data.status === 'partial'
}

function lookupDetail(call: ToolTrace, interrupted: boolean, followup: boolean): string {
  if (!call.finished) return interrupted ? '取证中断' : '正在获取资料'
  if (toolFailed(call)) return call.finished.data.status === 'partial' ? '部分资料获取失败' : '资料获取失败'
  if (followup && call.sentCount !== undefined) return '新增送模 ' + call.sentCount + ' 份'
  const { source_count: count, matches, directory } = call.finished.data
  if (typeof count === 'number' && count > 0) return '返回 ' + count + ' 份候选'
  if (Array.isArray(matches) && matches.length) return '定位 ' + matches.length + ' 处匹配'
  if (Array.isArray(directory) && directory.length) return '发现 ' + directory.length + ' 个网页'
  return '未取得资料'
}

export function buildAgentTrace(events: readonly RunEvent[], options: TraceOptions) {
  const calls = new Map<string, ToolTrace>()
  const sent = new Set<number>()
  const reviews: KnowledgeReview[] = []
  let selectedCount: number | undefined
  let answerStarted: RunEvent | undefined
  let checking: RunEvent | undefined
  let finished: RunEvent | undefined

  for (const event of events) {
    const id = event.data.call_id
    if (event.kind === 'knowledge_review_started') {
      reviews.push({ call: Number(event.data.call), started: event })
    } else if (event.kind === 'knowledge_reviewed') {
      const review = reviews.find(item => item.call === event.data.call)
      if (review) review.decision = event
    } else if (event.kind === 'tool_started' && typeof id === 'string') {
      calls.set(id, { started: event })
    } else if (event.kind === 'tool_finished' && typeof id === 'string') {
      const call = calls.get(id)
      if (call) call.finished = event
      const selection = event.data.selection
      if (selection && typeof selection === 'object' && 'citation_ids' in selection) {
        selectedCount = new Set(citationIds(selection.citation_ids)).size
      }
    } else if (event.kind === 'materials_prepared' && typeof id === 'string') {
      const call = calls.get(id)
      if (call) call.citationIds = citationIds(event.data.citation_ids)
    } else if (event.kind === 'sources_updated') {
      for (const citation of citationIds(event.data.citation_ids)) sent.add(citation)
    } else if (event.kind === 'model_started' && event.data.final === true) {
      answerStarted = event
    } else if (event.kind === 'answer_check_started') {
      checking = event
    } else if (event.kind === 'run_finished') {
      finished = event
    }
  }

  const phases: TracePhase[] = []
  const inProgress = options.loading && !finished
  for (const call of calls.values()) {
    if (!call.citationIds) continue
    const count = call.citationIds.filter(id => sent.has(id)).length
    if (count > 0 || call.citationIds.length === 0 || !inProgress) call.sentCount = count
  }
  const lookups = [...calls.values()].filter(call => call.started.data.tool !== 'finish_research')
  const [first, ...followups] = lookups
  const latestReview = reviews[reviews.length - 1]
  const reviewing = latestReview && !latestReview.decision
    && latestReview.started.sequence > (lookups[lookups.length - 1]?.started.sequence ?? 0)
  const lookupActive = inProgress && !answerStarted && !reviewing
  const lookupStatus = (group: ToolTrace[], active: boolean): TraceStatus => {
    if (active) return 'current'
    return group.some(call => toolFailed(call) || (!inProgress && !call.finished)) ? 'failed' : 'done'
  }

  if (first) {
    const duration = first.finished ? traceSeconds(first.finished.elapsed_ms - first.started.elapsed_ms) : ''
    phases.push({
      key: 'initial',
      label: first.started.data.tool === 'knowledge_base_search' ? '首次查库' : '首次取证',
      detail: [lookupDetail(first, !inProgress, false), duration].filter(Boolean).join(' · '),
      elapsedMs: (first.finished ?? first.started).elapsed_ms,
      status: lookupStatus([first], lookupActive && !followups.length),
    })
  } else if (inProgress && !answerStarted) {
    phases.push({
      key: 'initial', label: '正在准备取证', detail: '', elapsedMs: events[0]?.elapsed_ms, status: 'current',
    })
  }

  if (followups.length) {
    const latest = followups[followups.length - 1]
    const allKnowledge = followups.every(call => call.started.data.tool === 'knowledge_base_search')
    const additions = followups.map(call => toolFailed(call) ? undefined : call.sentCount)
    const detail = additions.every((count): count is number => count !== undefined)
      ? '新增送模 ' + (additions.length <= 3 ? additions.join(' / ') : additions.reduce((sum, count) => sum + count, 0)) + ' 份'
      : followups.map(call => lookupDetail(call, !inProgress, true)).join(' · ')
    phases.push({
      key: 'followup',
      label: (allKnowledge ? '模型补查' : '继续取证') + ' ×' + followups.length,
      detail,
      elapsedMs: (latest.finished ?? latest.started).elapsed_ms,
      status: lookupStatus(followups, lookupActive),
    })
  }

  if (latestReview) {
    const decision = latestReview.decision?.data.decision
    const detail = decision === 'answered' ? '已选定依据'
      : decision === 'repeated_call' ? '重复补查已拦截'
      : decision === 'insufficient' ? '仍缺资料'
        : reviewing ? (inProgress ? '正在核对' : '审查中断') : '需要补查'
    phases.push({
      key: 'review',
      label: '证据审查 ×' + reviews.length,
      detail,
      elapsedMs: (latestReview.decision ?? latestReview.started).elapsed_ms,
      status: reviewing ? (inProgress ? 'current' : 'failed') : 'done',
    })
  }

  if (answerStarted) {
    const used = selectedCount ?? options.sourceCount
    const detail = inProgress
      ? (checking ? '正在核对引用' : '正在生成回答')
      : options.failed ? (checking ? '引用核验未完成' : '生成未完成')
        : used > 0 ? '选用 ' + used + ' 份依据' : ''
    phases.push({
      key: 'answer',
      label: '生成并核验回答',
      detail,
      elapsedMs: (checking ?? answerStarted).elapsed_ms,
      status: inProgress ? 'current' : options.failed ? 'failed' : 'done',
    })
  }

  if (!inProgress && options.resultLabel) {
    phases.push({
      key: 'result',
      label: options.resultLabel,
      detail: '',
      elapsedMs: finished?.elapsed_ms,
      status: options.failed ? 'failed' : 'done',
    })
  }
  const decisions = reviews.flatMap(({ call, decision }) => {
    if (!decision) return []
    const data = decision.data
    if (data.decision === 'repeated_call') {
      return [{ call, title: '重复补查已拦截', detail: '未再次执行检索' }]
    }
    if (data.decision === 'search') {
      const leads = citationIds(data.based_on)
      const lookup = calls.get(String(data.call_id))
      const count = lookup?.sentCount
      const detail = [
        leads.length ? '线索来源 ' + leads.join('、') : '',
        '检索「' + data.query + '」',
        count === undefined ? '' : count ? '新增 ' + count + ' 份依据' : '未新增依据',
      ]
      return [{ call, title: '补查 · ' + data.gap, detail: detail.filter(Boolean).join(' · ') }]
    }
    const ids = citationIds(data.citation_ids)
    const missing = Array.isArray(data.missing) ? data.missing : []
    return [{
      call,
      title: missing.length ? '仍缺 · ' + missing.join('、') : '证据齐全',
      detail: ids.length ? '选定来源 ' + ids.join('、') : '未选定可引用的资料',
    }]
  })
  return { calls, phases, decisions }
}
