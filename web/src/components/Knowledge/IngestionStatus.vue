<script setup lang="ts">
import { computed } from 'vue'
import { STAGE_LABEL, STAGE_STATUS_LABEL } from '@/types'
import { formatDate } from '@/utils/format'
import type { DocItem, IngestionStage } from '@/types'

const props = defineProps<{ doc: DocItem; busy: boolean }>()
const emit = defineEmits<{ (e: 'retry', stage?: IngestionStage): void }>()
const stages: IngestionStage[] = ['parse', 'chunk', 'vector', 'keyword']
const allDone = computed(() => props.doc.ingestionStatus === 'ready')
</script>

<template>
  <section class="liquid-card mb-5 rounded-2xl p-4 glow-card">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <b class="flex items-center gap-2" :class="allDone ? 'text-emerald-300' : ''">
        <span class="pipeline__dot" :style="{ color: allDone ? '#10b981' : '#00c8ff' }" />
        {{ allDone ? '入库完成，可用于检索' : '入库进行中，请查看各阶段状态' }}
      </b>
      <el-button
        v-if="doc.ingestionStatus !== 'ready'"
        :loading="busy"
        :disabled="doc.ingestionStatus === 'processing'"
        type="primary"
        size="small"
        @click="emit('retry')"
      >
        {{ doc.ingestionStatus === 'failed' ? '从失败阶段继续' : '继续入库' }}
      </el-button>
    </div>

    <div class="pipeline">
      <template v-for="(name, i) in stages" :key="name">
        <span v-if="i" class="pipeline__link" :class="{ 'is-done': doc.stages[name].status === 'completed' }" />
        <span
          class="pipeline__node"
          :class="{
            'is-active': doc.stages[name].status === 'running',
            'is-done': doc.stages[name].status === 'completed' || doc.stages[name].status === 'skipped',
            'is-failed': doc.stages[name].status === 'failed',
          }"
        >
          <i class="pipeline__dot" />
          {{ STAGE_LABEL[name] }}
          <small class="opacity-70">{{ STAGE_STATUS_LABEL[doc.stages[name].status] }}</small>
        </span>
      </template>
    </div>

    <div class="mt-4 grid gap-2 md:grid-cols-4">
      <div v-for="name in stages" :key="name" class="min-w-0 overflow-hidden rounded-lg border border-[var(--line)] bg-[rgba(9,19,48,0.5)] p-3">
        <p class="flex items-center justify-between text-xs">
          <span class="text-[var(--text-3)]">{{ formatDate(doc.stages[name].updated_at, true) }}</span>
          <el-tag
            size="small"
            :type="doc.stages[name].status === 'failed' ? 'danger' : doc.stages[name].status === 'completed' || doc.stages[name].status === 'skipped' ? 'success' : 'info'"
          >
            {{ STAGE_STATUS_LABEL[doc.stages[name].status] }}
          </el-tag>
        </p>
        <p v-if="doc.stages[name].error" class="mt-2 max-h-28 overflow-y-auto break-all text-xs leading-relaxed text-rose-300">{{ doc.stages[name].error }}</p>
        <el-button
          v-if="doc.stages[name].status === 'failed'"
          class="mt-2"
          size="small"
          :disabled="busy || doc.ingestionStatus === 'processing'"
          @click="emit('retry', name)"
        >
          重试{{ STAGE_LABEL[name] }}
        </el-button>
      </div>
    </div>

    <p v-if="doc.stages.chunk.status !== 'completed' && doc.chunkCount" class="mt-3 text-xs text-[var(--text-3)]">
      保留的 {{ doc.chunkCount }} 个旧分块等待替换，当前不参与检索。
    </p>
    <p v-else class="mt-3 text-xs text-[var(--text-3)]">
      分块 {{ doc.chunkCount }} · 向量完成 {{ doc.embeddingCompletedCount }} · 待处理 {{ doc.embeddingPendingCount }} · 失败 {{ doc.embeddingFailedCount }}
    </p>
  </section>
</template>
