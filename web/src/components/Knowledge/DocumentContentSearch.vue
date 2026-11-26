<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { Search } from '@element-plus/icons-vue'
import type { InputInstance } from 'element-plus'
import { searchApi } from '@/api/search'
import type { SearchHit } from '@/types'

const props = defineProps<{ kbId: number }>()

type SearchState =
  | { status: 'loading' | 'failed'; query: string }
  | { status: 'complete'; query: string; hits: SearchHit[] }

const open = ref(false)
const searchInput = ref<InputInstance>()
const keyword = ref('')
const state = shallowRef<SearchState>()

async function searchContent() {
  const query = keyword.value.trim()
  if (!query || state.value?.status === 'loading') return

  state.value = { status: 'loading', query }
  try {
    const { results } = await searchApi.retrieve(props.kbId, query)
    state.value = { status: 'complete', query, hits: results }
  } catch {
    state.value = { status: 'failed', query }
  }
}
</script>

<template>
  <el-button class="!ml-0 shrink-0" :icon="Search" @click="open = true">搜正文</el-button>

  <el-dialog
    v-model="open"
    title="搜索当前知识库的正文"
    width="min(720px, calc(100% - 32px))"
    append-to-body
    @open-auto-focus="searchInput?.focus()"
  >
    <form class="flex items-center gap-2" @submit.prevent="searchContent">
      <el-input
        ref="searchInput"
        v-model="keyword"
        aria-label="正文搜索关键词"
        placeholder="输入关键词或短语"
        maxlength="2000"
      />
      <el-button
        type="primary"
        native-type="submit"
        :loading="state?.status === 'loading'"
        :disabled="!keyword.trim()"
      >
        搜索
      </el-button>
    </form>

    <p v-if="state?.status === 'loading'" class="mt-4 break-words text-ink-500" role="status">
      正在搜索「{{ state.query }}」…
    </p>
    <p v-else-if="state?.status === 'failed'" class="mt-4 break-words text-ink-600" role="alert">
      「{{ state.query }}」检索失败，请重试。
    </p>
    <template v-else-if="state?.status === 'complete'">
      <p class="my-4 break-words text-ink-600" role="status">
        <template v-if="state.hits.length">「{{ state.query }}」找到 {{ state.hits.length }} 个相关片段</template>
        <template v-else>未找到与「{{ state.query }}」相关的正文片段。</template>
      </p>
      <ul v-if="state.hits.length" class="max-h-[52vh] space-y-3 overflow-y-auto">
        <li v-for="hit in state.hits" :key="hit.chunkId" class="rounded-xl border border-ink-100 p-4">
          <RouterLink
            :to="{ name: 'doc-detail', params: { kbId, docId: hit.docId }, query: { chunkId: hit.chunkId } }"
            class="break-words font-medium text-brand-600 underline underline-offset-2"
            :aria-label="`查看《${hit.docName}》的原文分块`"
            @click="open = false"
          >
            {{ hit.docName }}
          </RouterLink>
          <p class="mt-2 whitespace-pre-wrap break-words leading-relaxed text-ink-700">{{ hit.content }}</p>
        </li>
      </ul>
    </template>
  </el-dialog>
</template>
