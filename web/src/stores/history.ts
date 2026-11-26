import { defineStore } from 'pinia'
import { useAccountItems } from '@/hooks/useAccountItems'
import type { SearchHistoryItem } from '@/types'

const MAX = 30

export const useSearchHistoryStore = defineStore('history', () => {
  const { items, update } = useAccountItems<SearchHistoryItem>('ai_kb_search_history')

  function add(query: string, resultCount: number) {
    const text = query.trim()
    if (!text) return
    const entry = {
      id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
      query: text,
      resultCount,
      timestamp: new Date().toISOString(),
    }
    update(current => [entry, ...current.filter(item => item.query !== text)].slice(0, MAX))
  }

  function remove(id: string) {
    update(current => current.filter(item => item.id !== id))
  }

  function clear() {
    update(() => [])
  }

  return { items, add, remove, clear }
})
