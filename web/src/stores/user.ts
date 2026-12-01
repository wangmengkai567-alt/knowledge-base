import { defineStore } from 'pinia'
import { ref, computed, onScopeDispose } from 'vue'
import { authApi } from '@/api/auth'
import type { User } from '@/types'

const ACCESS_TOKEN = 'access_token'

export const useUserStore = defineStore('user', () => {
  const token = ref(localStorage.getItem(ACCESS_TOKEN) ?? '')
  const user = ref<User | null>(null)
  const isLoggedIn = computed(() => !!token.value)
  const accountId = computed(() => {
    const id = user.value?.userId
    return typeof id === 'number' && Number.isSafeInteger(id) && id > 0 ? id : null
  })

  function isCurrentSession(sessionToken: string): boolean {
    return !!sessionToken && token.value === sessionToken && localStorage.getItem(ACCESS_TOKEN) === sessionToken
  }

  async function login(username: string, password: string) {
    const res = await authApi.login({ username, password })
    user.value = null
    localStorage.setItem(ACCESS_TOKEN, res.accessToken)
    localStorage.setItem('refresh_token', res.refreshToken)
    token.value = res.accessToken
    user.value = res.user
    return res
  }

  async function fetchMe() {
    const sessionToken = token.value
    if (!isCurrentSession(sessionToken)) return
    try {
      const profile = await authApi.me()
      if (isCurrentSession(sessionToken)) user.value = profile
    } catch {
      /* 请求层负责提示，账号身份未确认时不加载本地记录。 */
    }
  }

  function logout() {
    const ownsStoredSession = isCurrentSession(token.value)
    user.value = null
    token.value = ''
    if (ownsStoredSession) {
      localStorage.removeItem(ACCESS_TOKEN)
      localStorage.removeItem('refresh_token')
    }
  }

  function onSessionStorage(event: StorageEvent) {
    if (event.storageArea !== localStorage || (event.key !== ACCESS_TOKEN && event.key !== null)) return
    const nextToken = localStorage.getItem(ACCESS_TOKEN) ?? ''
    if (nextToken === token.value) return

    user.value = null
    token.value = nextToken
    window.location.reload()
  }

  window.addEventListener('storage', onSessionStorage)
  onScopeDispose(() => window.removeEventListener('storage', onSessionStorage))

  return { token, user, isLoggedIn, accountId, login, fetchMe, logout, isCurrentSession }
})
