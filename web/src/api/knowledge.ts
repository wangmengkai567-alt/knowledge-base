import { ElMessage } from 'element-plus'
import { get, post, patch, del } from './request'
import { KbStatus, KB_STATUS_LABEL } from '@/types'
import type { KnowledgeBase, KnowledgeBasePayload } from '@/types'

interface BackendKb {
  id: number
  name: string
  description: string
  icon: string
  status: number
  owner_id: number
  embedding_model: string
  chunk_strategy: string
  chunk_size: number
  chunk_overlap: number
  doc_count: number
  chunk_count: number
  created_at: string | null
  updated_at: string | null
}

function mapKb(k: BackendKb): KnowledgeBase {
  const status = (k.status ?? KbStatus.Normal) as KbStatus
  return {
    kbId: k.id,
    name: k.name,
    description: k.description || '',
    icon: k.icon || 'folder',
    docCount: k.doc_count ?? 0,
    chunkCount: k.chunk_count ?? 0,
    embeddingModel: k.embedding_model,
    chunkStrategy: k.chunk_strategy,
    chunkSize: k.chunk_size,
    chunkOverlap: k.chunk_overlap,
    status,
    statusDesc: KB_STATUS_LABEL[status] ?? '正常',
    createdBy: k.owner_id ? { userId: k.owner_id, nickname: '' } : undefined,
    createdAt: k.created_at || '',
    updatedAt: k.updated_at || '',
  }
}

function toCreateBody(payload: KnowledgeBasePayload) {
  return {
    name: payload.name,
    description: payload.description || '',
    icon: payload.icon || 'folder',
  }
}

export const knowledgeApi = {
  /** 加载知识库目录和问答重排能力。 */
  list: async () => {
    const res = await get<{
      knowledge_bases: BackendKb[]
      models_configured: boolean
      rag_rerank_available: boolean
      rag_rerank_default: boolean
    }>(
      '/v1/knowledge/bases',
    )
    if (!Array.isArray(res?.knowledge_bases) || typeof res.rag_rerank_available !== 'boolean' ||
        typeof res.rag_rerank_default !== 'boolean') {
      const message = '知识库接口版本不匹配，请启动当前版本的后端'
      ElMessage.error(message)
      throw new Error(message)
    }
    return {
      kbs: res.knowledge_bases.map(mapKb),
      modelsConfigured: res.models_configured !== false,
      rerankAvailable: res.rag_rerank_available,
      rerankDefault: res.rag_rerank_default,
    }
  },

  /** GET /api/v1/knowledge/bases/{kbId} */
  detail: (kbId: number): Promise<KnowledgeBase> =>
    get<BackendKb>(`/v1/knowledge/bases/${kbId}`).then(mapKb),

  /** POST /api/v1/knowledge/bases */
  create: (payload: KnowledgeBasePayload): Promise<KnowledgeBase> =>
    post<BackendKb>('/v1/knowledge/bases', toCreateBody(payload)).then(mapKb),

  /** PATCH /api/v1/knowledge/bases/{kbId} */
  update: (kbId: number, payload: KnowledgeBasePayload): Promise<KnowledgeBase> =>
    patch<BackendKb>(`/v1/knowledge/bases/${kbId}`, toCreateBody(payload)).then(mapKb),

  /** DELETE /api/v1/knowledge/bases/{kbId} → 204 */
  remove: (kbId: number): Promise<void> => del<void>(`/v1/knowledge/bases/${kbId}`),
}
