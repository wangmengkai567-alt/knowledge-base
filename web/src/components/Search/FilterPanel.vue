<script setup lang="ts">
import type { SearchFilters, SortOption } from '@/types'

const fileTypes = defineModel<SearchFilters['fileTypes']>('fileTypes', { required: true })
const timeRange = defineModel<SearchFilters['timeRange']>('timeRange', { required: true })
const sort = defineModel<SortOption>('sort', { required: true })
const docScope = defineModel<'all' | 'related'>('docScope', { required: true })

const fileOptions = [
  { value: 'pdf', label: 'PDF' },
  { value: 'md', label: 'Markdown' },
  { value: 'txt', label: 'TXT' },
]
</script>

<template>
  <div class="mb-4 border-b border-ink-100 pb-3">
    <p class="mb-2 text-xs text-ink-500">以下筛选仅作用于文档列表</p>
    <div class="flex flex-wrap items-center gap-2 text-xs text-ink-700">
      <select v-model="docScope" aria-label="文档范围" class="doc-filter">
        <option value="related">关联文档</option>
        <option value="all">全部命中文档</option>
      </select>
      <el-select
        v-model="fileTypes"
        multiple
        clearable
        collapse-tags
        aria-label="文件类型"
        placeholder="全部文件类型"
        size="small"
        class="!w-36"
      >
        <el-option v-for="type in fileOptions" :key="type.value" :label="type.label" :value="type.value" />
      </el-select>
      <select v-model="timeRange" aria-label="文档更新时间" class="doc-filter">
        <option value="">全部更新时间</option>
        <option value="day">最近一天</option>
        <option value="week">最近一周</option>
        <option value="month">最近一月</option>
        <option value="year">最近一年</option>
      </select>
      <select v-model="sort" aria-label="文档排序" class="doc-filter">
        <option value="relevance">按相关度</option>
        <option value="name">按文件名称</option>
      </select>
    </div>
  </div>
</template>

<style scoped>
.doc-filter {
  min-height: 26px;
  border: 1px solid rgba(128, 158, 255, 0.2);
  border-radius: 8px;
  background: rgba(9, 19, 48, 0.7);
  padding: 3px 8px;
  color: #b9c6e8;
  outline: none;
  transition: border-color 200ms ease, box-shadow 200ms ease;
}
.doc-filter:hover,
.doc-filter:focus {
  border-color: rgba(150, 170, 255, 0.5);
  box-shadow: 0 0 0 3px rgba(102, 85, 255, 0.12);
}
</style>
