<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/Common/PageHeader.vue'
import { modelSettingsApi, type ModelEndpoint, type ModelSettings, type ModelSettingsUpdate } from '@/api/modelSettings'
import { useKnowledgeStore } from '@/stores/knowledge'

const knowledge = useKnowledgeStore()
const cloudProviders = [
  ['openai', 'OpenAI 兼容'],
  ['aliyun', '阿里云'],
  ['deepseek', 'DeepSeek'],
  ['tencent', '腾讯云'],
  ['zhipu', '智谱'],
]
const rerankProviders = [['qwen', '千问'], ['zhipu', '智谱']]
const sections = [
  { kind: 'chat', title: '聊天模型', description: '生成答案，需要支持工具调用、结构化输出和用量返回。', providers: cloudProviders },
  { kind: 'embedding', title: 'Embedding 模型', description: '为文档分块和检索词生成向量。', providers: cloudProviders },
  { kind: 'rerank', title: 'Rerank 模型', description: '为知识库召回的资料重新排序。', providers: rerankProviders },
] as const

const draft = reactive({
  chat: { provider: 'openai', base_url: '', model: '', api_key: '', context_tokens: 32768 },
  embedding: { provider: 'openai', base_url: '', model: '', api_key: '', dimension: 1024, send_dimensions: false },
  rerank: { provider: 'qwen', base_url: '', model: '', api_key: '' },
})
const saved = ref<ModelSettings | null>(null)
const configureRerank = ref(false)
const loading = ref(true)
const saving = ref(false)
const loadFailed = ref(false)

function needsKey(kind: keyof ModelSettings) {
  const previous = saved.value?.[kind]
  const current = draft[kind]
  return !previous || previous.provider !== current.provider ||
    previous.base_url !== current.base_url.trim().replace(/\/$/, '')
}

const rebuilds = computed(() => {
  const before = saved.value?.embedding
  const next = draft.embedding
  return !before || needsKey('embedding') || before.model !== next.model.trim() ||
    before.dimension !== next.dimension || before.send_dimensions !== next.send_dimensions
})

function apply(settings: ModelSettings) {
  saved.value = settings
  for (const { kind } of sections) {
    if (settings[kind]) Object.assign(draft[kind], settings[kind])
    draft[kind].api_key = ''
  }
  configureRerank.value = !!settings.rerank
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    apply(await modelSettingsApi.load())
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

function endpoint(value: ModelEndpoint & { api_key: string }) {
  const apiKey = value.api_key.trim()
  return { provider: value.provider, base_url: value.base_url.trim(), model: value.model.trim(), api_key: apiKey || undefined }
}

async function save() {
  if (saving.value) return
  const settings: ModelSettingsUpdate = {
    chat: { ...endpoint(draft.chat), context_tokens: draft.chat.context_tokens },
    embedding: { ...endpoint(draft.embedding), dimension: draft.embedding.dimension, send_dimensions: draft.embedding.send_dimensions },
    rerank: configureRerank.value ? endpoint(draft.rerank) : null,
  }
  saving.value = true
  try {
    apply(await modelSettingsApi.save(settings))
    ElMessage.success('模型配置已保存')
    await knowledge.load({ refresh: true })
  } catch {
    // The request layer shows the API error.
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-4xl">
    <PageHeader title="模型设置" subtitle="配置当前账号用于问答和知识库的模型。" />
    <p v-if="loading" class="text-sm text-ink-400" role="status">正在读取模型配置…</p>
    <div v-else-if="loadFailed" class="flex items-center gap-4" role="status">
      <span>模型配置读取失败</span>
      <el-button @click="load">重试</el-button>
    </div>
    <form v-else class="space-y-4" @submit.prevent="save">
      <fieldset v-for="section in sections" :key="section.kind" :disabled="saving" class="model-card m-0 min-w-0">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 class="text-base font-semibold text-ink-900">{{ section.title }}</h2>
            <p class="mt-1 text-sm text-ink-500">{{ section.description }}</p>
          </div>
          <label v-if="section.kind === 'rerank'" class="flex select-none items-center gap-2 text-sm">
            <input v-model="configureRerank" type="checkbox">
            配置重排
          </label>
        </div>
        <div v-if="section.kind !== 'rerank' || configureRerank" class="mt-4 grid gap-x-5 gap-y-4 sm:grid-cols-2">
          <label class="model-field">
            <span>服务商</span>
            <select v-model="draft[section.kind].provider">
              <option v-for="[value, label] in section.providers" :key="value" :value="value">{{ label }}</option>
            </select>
          </label>
          <label class="model-field">
            <span>模型名称</span>
            <input v-model="draft[section.kind].model" required type="text" maxlength="128" placeholder="服务商提供的模型 ID">
          </label>
          <label class="model-field">
            <span>API 地址</span>
            <input v-model="draft[section.kind].base_url" required type="url" maxlength="2048" placeholder="https://">
          </label>
          <label class="model-field">
            <span>API Key</span>
            <input v-model="draft[section.kind].api_key" :required="needsKey(section.kind)" type="password"
              maxlength="2048" autocomplete="new-password" :placeholder="needsKey(section.kind) ? '请输入 API Key' : '已保存，留空保留'">
          </label>
          <label v-if="section.kind === 'chat'" class="model-field">
            <span>上下文窗口（token）</span>
            <input v-model.number="draft.chat.context_tokens" required type="number" min="4096" max="1000000">
          </label>
          <template v-if="section.kind === 'embedding'">
            <label class="model-field">
              <span>输出维度</span>
              <input v-model.number="draft.embedding.dimension" required type="number" min="1" max="4096">
            </label>
            <label class="flex items-center gap-2 self-end py-2 text-sm">
              <input v-model="draft.embedding.send_dimensions" type="checkbox">
              请求时发送 dimensions 参数
            </label>
          </template>
        </div>
      </fieldset>
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 pb-5">
        <el-button type="primary" native-type="submit" :loading="saving">{{ saving ? '正在保存' : '保存模型配置' }}</el-button>
        <p v-if="saving && rebuilds" class="text-sm text-ink-500" role="status">正在用已有分块重建向量，完成后生效。</p>
        <p v-else-if="rebuilds" class="text-sm text-ink-500">保存后将用已有分块重新生成向量。</p>
      </div>
    </form>
  </div>
</template>

<style scoped>
.model-card {
  padding: 1.2rem;
  border: 1px solid var(--line);
  border-radius: 1rem;
  background: var(--shell-panel, transparent);
}

.model-field {
  display: grid;
  gap: 0.35rem;
  min-width: 0;
  font-size: 0.875rem;
}

.model-field :is(input, select) {
  width: 100%;
  min-width: 0;
  height: 2.375rem;
  padding: 0 0.65rem;
  border: 1px solid var(--el-border-color);
  border-radius: 0.4rem;
  color: var(--el-text-color-primary);
  background: var(--el-fill-color-blank);
}

.model-field :is(input, select):focus-visible {
  outline: 2px solid var(--el-color-primary);
  outline-offset: 1px;
}
</style>
