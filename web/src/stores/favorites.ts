import { defineStore } from 'pinia'
import { useAccountItems } from '@/hooks/useAccountItems'
import type { FavoriteItem } from '@/types'

export const useFavoritesStore = defineStore('favorites', () => {
  const { items, update } = useAccountItems<FavoriteItem>('ai_kb_favorites')

  function has(chunkId: number): boolean {
    return items.value.some(item => item.chunkId === chunkId)
  }

  function remove(chunkId: number) {
    update(current => current.filter(item => item.chunkId !== chunkId))
  }

  function toggle({ kbId, docId, chunkId, docTitle }: Omit<FavoriteItem, 'savedAt'>) {
    update(current => current.some(item => item.chunkId === chunkId)
      ? current.filter(item => item.chunkId !== chunkId)
      : [{ kbId, docId, chunkId, docTitle, savedAt: new Date().toISOString() }, ...current])
  }

  return { items, has, remove, toggle }
})
