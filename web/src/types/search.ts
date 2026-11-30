/** 检索命中（前端聚合后的统一结构） */
export interface SearchHit {
  chunkId: number
  docId: number
  kbId: number
  /** 文档名称（带扩展名） */
  docName: string
  /** 文档标题（去扩展名后的可读标题） */
  docTitle: string
  /** 命中内容片段 */
  content: string
  /** 分块在文档中的位置序号 */
  position: number
  /** 父级文档类型（用于筛选） */
  fileType: string // pdf / md / txt
  /** 排序分；类型和计算方式见 scoreType / scoreMethod */
  score: number | null
  scoreType?: string | null
  scoreMethod?: string | null
  scores?: { kind: string; value: number; method: string }[]
  /** 关键词 */
  keywords: string[]
  /** 命中文档更新时间（ISO），供时间筛选 */
  updatedAt?: string
}

/** 一次显式提交的问答及其检索权限 */
export interface QuestionRequest {
  query: string
  kbIds: number[]
  allowWeb: boolean
  rerank?: boolean
}

/** 仅作用于检索结果列表 */
export interface SearchFilters {
  /** 文件类型筛选 */
  fileTypes: string[]
  /** 时间范围：day / week / month / year / '' */
  timeRange: '' | 'day' | 'week' | 'month' | 'year'
}

export type SortOption = 'relevance' | 'name'

interface SourceBase {
  citationId: number
  content: string
  truncated: boolean
}

export interface KnowledgeSource extends SourceBase {
  sourceType: 'knowledge_base'
  chunkIds: number[]
  segments: { chunk_id: number; position: number; start: number; end: number; content: string; code_ranges: [number, number][] }[]
  documentId: number
  documentFilename: string
  documentUpdatedAt: string | null
  kbId: number
}

export interface WebDirectoryEntry {
  source_id: string
  url: string
  title: string
  origin: 'user' | 'search'
  discovered_at: string
  read: boolean
}

export interface WebSource extends SourceBase {
  sourceType: 'web_search_summary' | 'web_page'
  url: string
  title: string
  fetchedAt: string
  sourceId: string
  start: number
  end: number
  totalChars: number
}

export type RagSource = KnowledgeSource | WebSource
export type RunStatus = 'running' | 'completed' | 'insufficient' | 'budget_exhausted' |
  'usage_unknown' | 'tool_failed' | 'model_failed' | 'internal_error' | 'invalid_answer' | 'timeout' | 'cancelled'

export interface TokenCountingMetadata {
  measurement: 'model_tokenizer_estimate' | 'utf8_request_estimate'
  model: string
  tokenizer_ref: string
  request_projection_version: 1
  safety_ratio: number
  fixed_reserve_tokens: number
}

export interface RunUsage {
  model_calls: number
  tool_calls: number
  prompt_tokens: number
  completion_tokens: number
  estimated_input_tokens: number
  settled_tokens: number
  actual_total_tokens: number | null
  reserved_tokens: number
  final_reserved_tokens: number
  calls: { run_id: string; call: number; phase: 'exploration' | 'final';
    estimated_input_tokens: number; output_limit: number; reservation: number;
    content_tokens: number; protocol_tokens: number; safety_tokens: number;
    state: 'reserved' | 'settled' | 'unknown'; prompt_tokens: number | null;
    completion_tokens: number | null; provider_total_tokens: number | null; unknown_reason: string | null }[]
  unreported_model_calls: number
}

export interface RunEvent {
  sequence: number
  kind: string
  elapsed_ms: number
  data: Record<string, unknown>
}

export interface EvidenceFragment {
  evidence_id: string
  run_id: string
  citation_id: number
  kind: 'text' | 'code'
  content: string
  origin: Record<string, string | number>
}

export interface RunResult {
  counting: TokenCountingMetadata
  runId: string
  answerContractVersion: 4
  evidenceCatalog: EvidenceFragment[]
  status: RunStatus
  stopReason: string
  explorationStopReason: string
  errorCode: string | null
  answer: string
  model: string
  sources: RagSource[]
  webDirectory: WebDirectoryEntry[]
  results: SearchHit[]
  usage: RunUsage
}

export interface SavedRun {
  question: QuestionRequest
  savedAt: string
  result: RunResult
  events: RunEvent[]
}

/** 收藏项 */
export interface FavoriteItem {
  chunkId: number
  docId: number
  kbId: number
  docTitle: string
  savedAt: string
}

/** 搜索历史项 */
export interface SearchHistoryItem {
  id: string
  query: string
  resultCount: number
  timestamp: string
  runId?: string
}
