import { ref, shallowRef, reactive, watch, onUnmounted } from 'vue'
import { searchApi } from '@/api/search'
import { useKnowledgeStore } from '@/stores/knowledge'
import { useSearchHistoryStore } from '@/stores/history'
import { useUserStore } from '@/stores/user'
import { usePagination } from './usePagination'
import type { QuestionRequest, SearchHit, SearchFilters, SortOption, RagSource, RunEvent, RunStatus, RunUsage, WebDirectoryEntry } from '@/types'

/** 后端一次问答产生回答、检索列表与实际送模资料。本地筛选只影响列表。 */
export function useSearch() {
  const knowledge = useKnowledgeStore()
  const history = useSearchHistoryStore()
  const user = useUserStore()
  const loading = ref(false)
  const submitted = shallowRef<(QuestionRequest & { kbNames: string[] }) | null>(null)
  const rawHits = ref<SearchHit[]>([])
  const allHits = ref<SearchHit[]>([])
  const answer = ref('')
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
  function cancel() {
    if (!loading.value || status.value !== 'running') return
    abort?.abort()
    loading.value = false
    status.value = 'cancelled'
    stopReason.value = 'user_cancelled'
    activeKey = ''
  }
  async function run(question: QuestionRequest) {
    const text = question.query.trim()
    const kbIds = [...new Set(question.kbIds)].sort((a, b) => a - b)
    const { allowWeb } = question
    const sessionToken = user.token
    if (!text || !kbIds.length || !user.isCurrentSession(sessionToken)) return
    const key = JSON.stringify([text, kbIds, allowWeb])
    if (loading.value && key === activeKey) return
    abort?.abort()
    const controller = new AbortController()
    abort = controller
    const signal = controller.signal
    const isActive = () => !signal.aborted && abort === controller && user.isCurrentSession(sessionToken)
    activeKey = key
    submitted.value = { query: text, kbIds, allowWeb, kbNames: kbIds.map(knowledge.getKbName) }
    loading.value = true
    error.value = ''
    answer.value = ''
    sources.value = []
    webDirectory.value = []
    rawHits.value = []
    generatedAt.value = ''
    runId.value = ''
    status.value = 'running'
    stopReason.value = ''
    explorationStopReason.value = ''
    events.value = []
    usage.value = null
    recompute()
    try {
      await searchApi.ragSummaryStream(kbIds[0], text, 8, (message) => {
        // 排队中的回调也必须属于当前请求和登录会话。
        if (!isActive()) return
        if (message.type === 'event') {
          runId.value = message.runId
          events.value.push(message.event)
          if (message.directory) webDirectory.value = message.directory
          if (message.event.kind === 'run_finished') {
            status.value = message.event.data.status as RunStatus
            stopReason.value = String(message.event.data.stop_reason)
            explorationStopReason.value = String(message.event.data.exploration_stop_reason)
          }
          if (message.sources) {
            sources.value = message.sources
            rawHits.value = message.results!
            recompute()
          }
        } else {
          // 过程事件只展示进度与资料，最终 result 到达后才更新完整答案与用量。
          const result = message.result
          runId.value = result.runId
          status.value = result.status
          stopReason.value = result.stopReason
          explorationStopReason.value = result.explorationStopReason
          answer.value = result.answer
          sources.value = result.sources
          webDirectory.value = result.webDirectory
          rawHits.value = result.results
          usage.value = result.usage
          generatedAt.value = new Date().toISOString()
          recompute()
        }
      }, signal, kbIds, allowWeb)
      if (!isActive()) return
      history.add(text, rawHits.value.length)
    } catch (cause: unknown) {
      if (!isActive()) return
      error.value = cause instanceof Error ? cause.message : '问答连接失败'
      answer.value = ''
      status.value = null
    } finally {
      if (abort === controller) {
        loading.value = false
        activeKey = ''
      }
    }
  }
  watch(() => [filters.fileTypes.join(','), filters.timeRange, sort.value], recompute)
  onUnmounted(() => abort?.abort())
  return { loading, submitted, allHits, answer, sources, webDirectory, error, generatedAt,
    runId, status, stopReason, explorationStopReason, events, usage, cancel, filters, sort, page, pageSize, run, setPage, changeSize }
}
