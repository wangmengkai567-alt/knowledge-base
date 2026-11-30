import { API_BASE_URL, get, post } from './request'
import { fileExt } from '@/utils/format'
import type { QuestionRequest, SearchHit, RagSource, RunEvent, RunResult, SavedRun, TokenCountingMetadata, WebDirectoryEntry } from '@/types'

/** 去掉扩展名作为可读标题 */
function stripExt(name: string): string {
  const i = name.lastIndexOf('.')
  return i > 0 ? name.slice(0, i) : name
}

function mapSource(s: any): RagSource {
  const base = { citationId: s.citation_id, sourceType: s.source_type,
    content: s.content, truncated: s.truncated }
  if (s.source_type === 'knowledge_base') return {
    ...base, sourceType: 'knowledge_base', chunkIds: s.chunk_ids, segments: s.segments,
    documentId: s.document_id, documentFilename: s.document_filename,
    documentUpdatedAt: s.document_updated_at, kbId: s.knowledge_base_id,
  }
  if (s.source_type === 'web_search_summary' || s.source_type === 'web_page') return {
    ...base, sourceType: s.source_type, url: s.url, title: s.title, fetchedAt: s.fetched_at,
    sourceId: s.source_id, start: s.start, end: s.end, totalChars: s.total_chars,
  }
  throw new Error('未知的资料来源类型')
}

function mapHit(r: any): SearchHit {
  return {
    chunkId: r.chunk_id, docId: r.document_id, kbId: r.knowledge_base_id,
    docName: r.document_filename, docTitle: stripExt(r.document_filename),
    content: r.content, position: r.position, fileType: fileExt(r.document_filename),
    score: r.score, scoreType: r.score_type, scoreMethod: r.score_method, scores: r.scores,
    keywords: [], updatedAt: r.document_updated_at || undefined,
  }
}

function assertRunVersion(data: { version?: unknown; tool_contract_version?: unknown; answer_contract_version?: unknown }) {
  if (data.version !== 6 || data.tool_contract_version !== 3 || data.answer_contract_version !== 4) {
    throw new Error('问答协议已更新，请刷新页面')
  }
}

function assertCounting(data: { counting?: TokenCountingMetadata }) {
  const counting = data.counting
  if (!counting || !['model_tokenizer_estimate', 'utf8_request_estimate'].includes(counting.measurement) ||
      counting.request_projection_version !== 1 || !counting.tokenizer_ref) {
    throw new Error('问答计量信息不完整，请刷新页面')
  }
}

function mapRunResult(data: any): RunResult {
  return {
    runId: data.run_id, counting: data.counting, answerContractVersion: data.answer_contract_version,
    evidenceCatalog: data.evidence_catalog, status: data.status, stopReason: data.stop_reason,
    explorationStopReason: data.exploration_stop_reason, errorCode: data.error_code,
    answer: data.answer, model: data.model, usage: data.usage,
    sources: data.sources.map(mapSource), webDirectory: data.web_directory, results: data.retrieval_results.map(mapHit),
  }
}

interface SavedRunResponse {
  query: string
  knowledge_base_ids: number[]
  allow_web: boolean
  rerank: boolean | null
  saved_at: string
  result: {
    version: number
    tool_contract_version: number
    answer_contract_version: number
    run_id: string
    status: string
    events: RunEvent[]
    counting: TokenCountingMetadata
  }
}

export type RagStreamHandler = (event:
  | { type: 'event'; runId: string; event: RunEvent; sources?: RagSource[]; results?: SearchHit[]; directory?: WebDirectoryEntry[] }
  | { type: 'answer_chunk'; runId: string; text: string; sources?: RagSource[] }
  | { type: 'result'; result: RunResult }
) => void

/** 网络数据块不等于 SSE 事件：先增量解码 UTF-8，再按空行拼出完整帧。 */
async function readSseStream(res: Response, onEvent: (data: any) => void): Promise<void> {
  if (!res.body) throw new Error('问答连接没有响应正文')
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finished = false
  try {
    while (!finished) {
      const { done, value } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      let end: number
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, end)
        buffer = buffer.slice(end + 2)
        const data = frame.split('\n').filter(line => line.startsWith('data:'))
          .map(line => line.slice(5).trimStart()).join('\n')
        if (data === '[DONE]') { finished = true; break }
        if (data) onEvent(JSON.parse(data))
      }
      // 读到连接结束仍不等于协议完成，必须收到服务端的 [DONE] 标记。
      if (done && !finished) throw new Error('问答连接中断，请重新提问')
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

/** 单知识库检索（策略由后端配置）：POST /api/v1/knowledge/bases/{kbId}/retrieve */
export const searchApi = {
  retrieve: (
    kbId: number,
    query: string,
    topK = 10,
  ): Promise<{ results: SearchHit[]; total: number }> =>
    post<{ query: string; knowledge_base_id: number; results: any[]; total: number }>(
      `/v1/knowledge/bases/${kbId}/retrieve`,
      { query, top_k: topK },
    ).then((res) => ({
      results: res.results.map(mapHit),
      total: res.total,
    })),

  async savedRun(runId: string, signal: AbortSignal): Promise<SavedRun> {
    const data = await get<SavedRunResponse>(`/v1/rag/runs/${encodeURIComponent(runId)}`, undefined, { signal })
    assertRunVersion(data.result)
    assertCounting(data.result)
    if (data.result.run_id !== runId || data.result.status !== 'completed') {
      throw new Error('原答案不可用')
    }
    return {
      question: {
        query: data.query,
        kbIds: data.knowledge_base_ids,
        allowWeb: data.allow_web,
        rerank: data.rerank ?? undefined,
      },
      savedAt: data.saved_at,
      result: mapRunResult(data.result),
      events: data.result.events,
    }
  },

  /**
   * SSE 流式 RAG：POST /api/v1/knowledge/bases/{kbId}/rag/query/stream
   * EventSource 只支持 GET，因此用 fetch + ReadableStream 解析 data: 行。
   */
  ragSummaryStream: async (
    question: QuestionRequest,
    topK: number,
    onEvent: RagStreamHandler,
    signal: AbortSignal,
  ): Promise<RunResult> => {
    const token = localStorage.getItem('access_token')
    const { query, kbIds, allowWeb, rerank } = question
    const res = await fetch(`${API_BASE_URL}/v1/knowledge/bases/${kbIds[0]}/rag/query/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        query,
        top_k: topK,
        knowledge_base_ids: kbIds,
        allow_web: allowWeb,
        rerank,
      }),
      signal,
    })
    if (res.status === 401) {
      if (token && localStorage.getItem('access_token') === token) {
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
        if (location.pathname !== '/login') location.href = '/login'
      }
      throw new Error('Unauthorized')
    }
    if (!res.ok) {
      let msg = `RAG stream failed (${res.status})`
      try {
        const err = await res.json()
        msg = err.message || msg
      } catch {
        /* ignore */
      }
      throw new Error(msg)
    }
    // 独立校验协议版本、运行编号和事件顺序，避免将不同运行或缺失事件的结果拼接。
    let runId = ''
    let sequence = 0
    let result: RunResult | undefined
    await readSseStream(res, (data) => {
      assertRunVersion(data)
      if (data.type === 'error') throw new Error(data.error)
      assertCounting(data)
      if (result) throw new Error('收到终态之后的问答事件')
      if (!data.run_id || (runId && runId !== data.run_id)) throw new Error('问答运行编号不一致')
      runId = data.run_id
      if (data.type === 'event') {
        if (data.sequence !== sequence + 1) throw new Error('问答过程事件次序不完整')
        sequence = data.sequence
        onEvent({ type: 'event', runId, event: {
          sequence, kind: data.kind, elapsed_ms: data.elapsed_ms, data: data.data,
        }, ...(data.kind === 'sources_updated' ? {
          sources: data.data.sources.map(mapSource), results: data.data.retrieval_results.map(mapHit),
        } : {}), ...(data.kind === 'web_directory_updated' ? { directory: data.data.directory } : {}) })
      } else if (data.type === 'answer_chunk') {
        if (typeof data.text !== 'string' || !data.text || (data.sources !== undefined && !Array.isArray(data.sources))) {
          throw new Error('答案条目格式无效')
        }
        onEvent({ type: 'answer_chunk', runId, text: data.text, sources: data.sources?.map(mapSource) })
      } else if (data.type === 'result') {
        result = mapRunResult(data)
        onEvent({ type: 'result', result })
      } else throw new Error('未知的问答事件')
    })
    if (!result) throw new Error('问答没有返回结束状态，请重新提问')
    return result
  },
}
