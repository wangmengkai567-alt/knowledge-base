import { defineStore } from 'pinia'
import { ref } from 'vue'
import { knowledgeApi } from '@/api/knowledge'
import type { KnowledgeBase, KnowledgeBasePayload } from '@/types'

export const useKnowledgeStore = defineStore('knowledge', () => {
  const kbs = ref<KnowledgeBase[]>([])
  const loading = ref(false)
  const modelsConfigured = ref<boolean | null>(null)
  const rerankAvailable = ref(false)
  const rerankDefault = ref(false)

  // 知识库目录、计数和重排能力来自 GET /api/v1/knowledge/bases。
  let loadPromise: Promise<void> | null = null

  async function load(params: { keyword?: string; refresh?: boolean } = {}) {
    if (loadPromise) {
      if (!params.refresh) return loadPromise
      await loadPromise
    }
    if (!params.refresh && kbs.value.length > 0) return
    loading.value = true
    loadPromise = (async () => {
      try {
        const catalog = await knowledgeApi.list()
        kbs.value = catalog.kbs
        modelsConfigured.value = catalog.modelsConfigured
        rerankAvailable.value = catalog.rerankAvailable
        rerankDefault.value = catalog.rerankDefault
      } finally {
        loading.value = false
        loadPromise = null
      }
    })()
    return loadPromise
  }

  async function create(payload: KnowledgeBasePayload): Promise<KnowledgeBase> {
    const kb = await knowledgeApi.create(payload)
    kbs.value.push(kb)
    return kb
  }

  async function update(kbId: number, payload: KnowledgeBasePayload): Promise<KnowledgeBase> {
    const kb = await knowledgeApi.update(kbId, payload)
    const idx = kbs.value.findIndex((k) => k.kbId === kbId)
    if (idx !== -1) kbs.value[idx] = kb
    return kb
  }

  async function remove(kbId: number): Promise<void> {
    await knowledgeApi.remove(kbId)
    kbs.value = kbs.value.filter((k) => k.kbId !== kbId)
  }

  function getKbName(id: number): string {
    return kbs.value.find((k) => k.kbId === id)?.name || `知识库 ${id}`
  }

  return { kbs, loading, modelsConfigured, rerankAvailable, rerankDefault, load, create, update, remove, getKbName }
})
