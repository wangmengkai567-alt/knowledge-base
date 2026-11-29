import { ref, shallowRef, reactive, watch, onUnmounted, nextTick } from 'vue'
import { isAxiosError } from 'axios'
import { searchApi } from '@/api/search'
import { useKnowledgeStore } from '@/stores/knowledge'
import { useSearchHistoryStore } from '@/stores/history'
import { useUserStore } from '@/stores/user'
import { usePagination } from './usePagination'
import type { QuestionRequest, SearchHit, SearchFilters, SortOption, RagSource, RunEvent, RunResult, RunStatus, RunUsage, WebDirectoryEntry } from '@/types'

/** 后端一次问答产生回答、检索列表与实际送模资料。本地筛选只影响列表。 */
export function useSearch() {
  const knowledge = useKnowledgeStore()
  const history = useSearchHistoryStore()
  const user = useUserStore()
  const loading = ref(false)
  const restoring = ref(false)
  const restoreError = ref('')
  const viewingSaved = ref(false)
  const submitted = shallowRef<(QuestionRequest & { kbNames: string[] }) | null>(null)
  const rawHits = ref<SearchHit[]>([])
  const allHits = ref<SearchHit[]>([])
  const answer = ref('')
  const answerPreview = ref('')
  const sources = ref<RagSource[]>([])
  const webDirectory = ref<WebDirectoryEntry[]>([])
  const error = ref('')
  const generatedAt = ref('')
  const runId = ref('')
  const status = ref<RunStatus | null>(null)
  const stopReason = ref('')
  const explorationStopReason = ref('')
  const events = ref<RunEvent[]>([])
  const usage = ref<RunUsage | null>(null)
  const filters = reactive<SearchFilters>({ fileTypes: [], timeRange: '' })
  const sort = ref<SortOption>('relevance')
  const { page, pageSize, setPage, changeSize, reset } = usePagination(8)
  let abort: AbortController | null = null
  let activeKey = ''
  // 文件类型、时间与名称排序只调整列表，不改变本次答案及实际引用来源。
  function recompute() {
    let list = [...rawHits.value]
    if (filters.fileTypes.length) {
      list = list.filter(hit => filters.fileTypes.includes(hit.fileType === 'markdown' ? 'md' : hit.fileType))
    }
    if (filters.timeRange) {
      const days = { day: 1, week: 7, month: 30, year: 365 }[filters.timeRange]!
      const cutoff = Date.now() - days * 86400000
      list = list.filter((hit) => hit.updatedAt && new Date(hit.updatedAt).getTime() >= cutoff)
    }
    const seen = new Set<number>()
    list = list.filter((hit) => {
      if (seen.has(hit.docId)) return false
      seen.add(hit.docId)
      return true
    })
    if (sort.value === 'name') list.sort((a, b) => a.docTitle.localeCompare(b.docTitle, 'zh'))
    allHits.value = list
    reset()
  }
  function clear() {
    abort?.abort()
    abort = null
    activeKey = ''
    loading.value = false
    restoring.value = false
    restoreError.value = ''
    viewingSaved.value = false
    submitted.value = null
    error.value = ''
    answer.value = ''
    answerPreview.value = ''
    sources.value = []
    webDirectory.value = []
    rawHits.value = []
    generatedAt.value = ''
    runId.value = ''
    status.value = null
    stopReason.value = ''
    explorationStopReason.value = ''
    events.value = []
    usage.value = null
    recompute()
  }

  function showResult(result: RunResult) {
    runId.value = result.runId
    status.value = result.status
    stopReason.value = result.stopReason
    explorationStopReason.value = result.explorationStopReason
    answerPreview.value = ''
    answer.value = result.answer
    sources.value = result.sources
    webDirectory.value = result.webDirectory
    rawHits.value = result.results
    usage.value = result.usage
    recompute()
  }

  async function restore(id: string) {
    clear()
    const sessionToken = user.token
    if (!user.isCurrentSession(sessionToken)) return
    const controller = new AbortController()
    abort = controller
    restoring.value = true
    const isActive = () => !controller.signal.aborted && abort === controller && user.isCurrentSession(sessionToken)
    try {
      const saved = await searchApi.savedRun(id, controller.signal)
      if (!isActive()) return
      const question = saved.question
      submitted.value = { ...question, kbNames: question.kbIds.map(knowledge.getKbName) }
      events.value = saved.events
      generatedAt.value = saved.savedAt
      viewingSaved.value = true
      showResult(saved.result)
      return question
    } catch (cause) {
      if (isActive()) restoreError.value = isAxiosError(cause) && cause.response?.status === 404
        ? '原答案不可用或已超过七天保留期限。'
        : '暂时无法读取原答案，请稍后重试。'
    } finally {
      if (abort === controller) restoring.value = false
    }
  }

  function cancel() {
    if (!loading.value || status.value !== 'running') return
    abort?.abort()
    answerPreview.value = ''
    loading.value = false
    status.value = 'cancelled'
    stopReason.value = 'user_cancelled'
    activeKey = ''
  }
  async function run(question: QuestionRequest, submittedAt: number) {
    const text = question.query.trim()
    const kbIds = [...new Set(question.kbIds)].sort((a, b) => a - b)
    const { allowWeb, rerank } = question
    const request = { query: text, kbIds, allowWeb, rerank }
    const sessionToken = user.token
    if (!text || !kbIds.length || !user.isCurrentSession(sessionToken)) return
    const key = JSON.stringify(request)
    if (loading.value && key === activeKey) return
    clear()
    const controller = new AbortController()
    abort = controller
    const signal = controller.signal
    const isActive = () => !signal.aborted && abort === controller && user.isCurrentSession(sessionToken)
    activeKey = key
    submitted.value = { ...request, kbNames: kbIds.map(knowledge.getKbName) }
    loading.value = true
    status.value = 'running'
    let terminal: RunEvent | undefined
    const recordLatency = (outcome: RunStatus | 'client_error') => {
      const detail = {
        run_id: runId.value,
        status: outcome,
        knowledge_base_count: kbIds.length,
        rerank,
        server_ms: terminal?.elapsed_ms ?? null,
        stages: terminal?.data.latency ?? null,
      }
      // 等待 Vue 更新最终答案或错误提示的 DOM，再读取浏览器端耗时。
      void nextTick(() => {
        if (isActive()) performance.measure('rag-answer-rendered', { start: submittedAt, detail })
      })
    }
    try {
      const result = await searchApi.ragSummaryStream(request, 8, (message) => {
        // 排队中的回调也必须属于当前请求和登录会话。
        if (!isActive()) return
        if (message.type === 'event') {
          runId.value = message.runId
          events.value.push(message.event)
          if (message.directory) webDirectory.value = message.directory
          if (message.event.kind === 'run_finished') {
            terminal = message.event
            status.value = message.event.data.status as RunStatus
            stopReason.value = String(message.event.data.stop_reason)
            explorationStopReason.value = String(message.event.data.exploration_stop_reason)
            if (!['completed', 'insufficient', 'budget_exhausted'].includes(status.value)) answerPreview.value = ''
          }
          if (message.sources) {
            sources.value = message.sources
            rawHits.value = message.results!
            recompute()
          }
        } else if (message.type === 'answer_chunk') {
          const first = !answerPreview.value
          if (message.sources) sources.value = message.sources
          answerPreview.value = first ? message.text : answerPreview.value + '\n\n' + message.text
          if (first) void nextTick(() => {
            if (isActive() && answerPreview.value) {
              performance.measure('rag-first-answer-rendered', { start: submittedAt, detail: { run_id: message.runId } })
            }
          })
        } else {
          showResult(message.result)
          generatedAt.value = new Date().toISOString()
          recordLatency(message.result.status)
        }
      }, signal)
      if (!isActive()) return
      const completedRunId = result.status === 'completed' ? result.runId : undefined
      history.add(text, rawHits.value.length, completedRunId)
      return completedRunId
    } catch (cause: unknown) {
      if (!isActive()) return
      error.value = cause instanceof Error ? cause.message : '问答连接失败'
      answer.value = ''
      answerPreview.value = ''
      status.value = null
      recordLatency('client_error')
    } finally {
      if (abort === controller) {
        loading.value = false
        activeKey = ''
      }
    }
  }
  watch(() => [filters.fileTypes.join(','), filters.timeRange, sort.value], recompute)
  onUnmounted(() => abort?.abort())
  return { loading, restoring, restoreError, viewingSaved, submitted, allHits, answer, answerPreview, sources, webDirectory, error, generatedAt,
    runId, status, stopReason, explorationStopReason, events, usage, cancel, filters, sort, page, pageSize, run, restore, clear, setPage, changeSize }
}
