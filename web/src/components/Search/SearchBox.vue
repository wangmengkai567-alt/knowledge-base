<script setup lang="ts">
import { computed } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { useKnowledgeStore } from '@/stores/knowledge'
import { useMagnetic } from '@/hooks/useMouseMotion'
import type { QuestionRequest } from '@/types'

withDefaults(defineProps<{ hero?: boolean; submitLabel?: string }>(), { submitLabel: '提问' })

const query = defineModel<string>({ required: true })
const kbIds = defineModel<number[]>('kbIds', { required: true })
const allowWeb = defineModel<boolean>('allowWeb', { required: true })
const rerank = defineModel<boolean | null>('rerank', { required: true })
const emit = defineEmits<{ submit: [question: QuestionRequest] }>()

const knowledge = useKnowledgeStore()
const selectedRerank = computed({
  get: () => knowledge.rerankAvailable && (rerank.value ?? knowledge.rerankDefault),
  set: (enabled: boolean) => { rerank.value = enabled },
})
const magnetic = useMagnetic(0.16)
const maxKnowledgeBases = 50
const availableIds = computed(() => new Set(knowledge.kbs.map(kb => kb.kbId)))
const scope = computed(() => kbIds.value.length ? kbIds.value : [...availableIds.value])
const scopeError = computed(() => {
  if (knowledge.loading) return '正在加载知识库…'
  if (knowledge.modelsConfigured === false) return '请先配置聊天和 Embedding 模型'
  if (!availableIds.value.size) return '请先创建知识库'
  if (scope.value.some(id => !availableIds.value.has(id))) return '所选知识库已不可用，请重新选择'
  if (scope.value.length > maxKnowledgeBases) return '每次最多选择 50 个知识库'
  return ''
})

function submit() {
  const text = query.value.trim()
  if (!text || scopeError.value) return
  emit('submit', {
    query: text,
    kbIds: [...scope.value],
    allowWeb: allowWeb.value,
    rerank: selectedRerank.value,
  })
}
</script>

<template>
  <form :class="hero ? 'relative max-w-[760px]' : 'rounded-2xl border border-[var(--line)] bg-[rgba(14,28,68,0.58)] p-4 backdrop-blur-xl'" @submit.prevent="submit">
    <div :class="hero ? 'hero-search' : 'search-composer is-md'">
      <el-icon v-if="!hero" class="shrink-0 text-ink-400"><Search /></el-icon>
      <input
        v-model="query"
        :class="{ 'search-composer__input': !hero }"
        aria-label="问题"
        placeholder="输入关键词或自然语言问题"
        maxlength="4000"
      />
      <button
        :class="hero ? 'btn-shine' : 'search-composer__submit'"
        class="shrink-0 disabled:opacity-60"
        type="submit"
        :disabled="!query.trim() || !!scopeError"
        @pointermove="hero && magnetic.onMove($event)"
        @pointerleave="hero && magnetic.onLeave($event)"
      >
        {{ submitLabel }}
      </button>
    </div>
    <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" :class="hero ? 'text-white/90' : 'text-ink-300'">
      <div class="flex min-w-0 max-w-full items-center gap-2">
        <span class="shrink-0">知识库</span>
        <el-select
          v-model="kbIds"
          multiple
          clearable
          collapse-tags
          collapse-tags-tooltip
          filterable
          :multiple-limit="maxKnowledgeBases"
          :loading="knowledge.loading"
          aria-label="提问知识库"
          placeholder="全部知识库"
          size="small"
          class="!w-48 min-w-0"
        >
          <el-option v-for="kb in knowledge.kbs" :key="kb.kbId" :label="kb.name" :value="kb.kbId" />
        </el-select>
      </div>
      <label class="inline-flex items-center gap-1.5">
        <input v-model="allowWeb" type="checkbox" />
        允许联网
      </label>
      <label class="inline-flex items-center gap-1.5" title="对召回资料重新排序，关闭可缩短等待时间">
        <input v-model="selectedRerank" type="checkbox" :disabled="!knowledge.rerankAvailable" />
        Rerank 重排
        <span v-if="!knowledge.rerankAvailable" class="opacity-70">{{ knowledge.loading ? '检测中' : '不可用' }}</span>
      </label>
      <span v-if="allowWeb">仅外发必要公开关键词</span>
      <RouterLink v-if="!knowledge.loading && knowledge.modelsConfigured === false" :to="{ name: 'model-settings' }" class="font-medium underline underline-offset-2">
        {{ scopeError }}
      </RouterLink>
      <span v-else-if="scopeError" role="status">{{ scopeError }}</span>
    </div>
  </form>
</template>
