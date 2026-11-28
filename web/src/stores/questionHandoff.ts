import { defineStore } from 'pinia'
import { shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { QuestionRequest } from '@/types'

/** 首页提交的问答只交给结果页一次，刷新或返回时不会重新发送。 */
export const useQuestionHandoffStore = defineStore('questionHandoff', () => {
  const pending = shallowRef<{ question: QuestionRequest; submittedAt: number } | null>(null)
  const { currentRoute } = useRouter()

  watch(currentRoute, (_, from) => {
    if (from.name === 'search') pending.value = null
  }, { flush: 'sync' })

  function take() {
    const question = pending.value
    pending.value = null
    return question
  }

  return { pending, take }
})
