import { computed, onScopeDispose, shallowRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'

function readItems<T>(key: string): T[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
    return Array.isArray(data) ? data : []
  } catch {
    return []
  }
}

export function useAccountItems<T>(prefix: string) {
  const user = useUserStore()
  const key = computed(() => user.accountId === null ? null : `${prefix}:${user.accountId}`)
  const items = shallowRef<T[]>([])

  watch(key, activeKey => {
    items.value = activeKey ? readItems<T>(activeKey) : []
  }, { immediate: true, flush: 'sync' })

  function update(change: (current: T[]) => T[]) {
    const activeKey = key.value
    if (!activeKey || !user.isCurrentSession(user.token)) return

    const next = change(readItems<T>(activeKey))
    try {
      localStorage.setItem(activeKey, JSON.stringify(next))
      items.value = next
    } catch {
      ElMessage.error('浏览器无法保存记录')
    }
  }

  function onStorage(event: StorageEvent) {
    const activeKey = key.value
    if (event.storageArea === localStorage && activeKey &&
        (event.key === activeKey || event.key === null) && user.isCurrentSession(user.token)) {
      items.value = readItems<T>(activeKey)
    }
  }

  window.addEventListener('storage', onStorage)
  onScopeDispose(() => window.removeEventListener('storage', onStorage))

  return { items, update }
}
