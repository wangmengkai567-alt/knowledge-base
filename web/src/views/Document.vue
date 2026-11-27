<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { UploadInstance, UploadRequestOptions } from 'element-plus'
import { documentApi } from '@/api/document'
import { knowledgeApi } from '@/api/knowledge'
import DocumentList from '@/components/Knowledge/DocumentList.vue'
import HoloDocument from '@/components/Visual/HoloDocument.vue'
import type { DocDetail, DocItem, KnowledgeBase } from '@/types'

const props = defineProps<{ kbId: string }>()
const router = useRouter()
const kbId = computed(() => Number(props.kbId))

type UploadAttempt = {
  kbId: number
  name: string
  size: number
  priorDocIds: Set<number>
}

type UploadState =
  | { phase: 'sending'; attempt: UploadAttempt; percent: number | null }
  | { phase: 'waiting' | 'checking' | 'checked' | 'unverified'; attempt: UploadAttempt }
  | { phase: 'saved'; attempt: UploadAttempt; docId: number }

const docs = ref<DocDetail[]>([])
const loading = ref(false)
const uploadRef = ref<UploadInstance>()
const kb = ref<KnowledgeBase | null>(null)
const upload = shallowRef<UploadState | null>(null)
const uploadBusy = computed(() => ['sending', 'waiting', 'checking'].includes(upload.value?.phase ?? ''))
const uploadDocuments = computed(() => {
  const state = upload.value
  if (state?.phase === 'saved') return docs.value.filter(doc => doc.docId === state.docId)
  if (state?.phase !== 'checked') return []

  const { priorDocIds, name, size } = state.attempt
  return docs.value.filter(doc =>
    !priorDocIds.has(doc.docId) && doc.file?.originalName === name && doc.fileSize === size,
  )
})
const ingestionLabel: Record<DocItem['ingestionStatus'], string> = {
  pending: '待处理', processing: '入库中', failed: '入库失败', ready: '已入库',
}

/** 上传流水线只反映真实阶段：传输进度来自 axios，入库阶段来自后端 stages。 */
const uploadPipeline = computed(() => {
  const state = upload.value
  if (!state) return [] as { label: string; status: 'done' | 'active' | 'failed' | 'idle' }[]
  const doc = uploadDocuments.value[0]
  const nodes: { label: string; status: 'done' | 'active' | 'failed' | 'idle' }[] = [
    { label: '传输', status: state.phase === 'sending' ? 'active' : 'done' },
    {
      label: '保存',
      status: ['checking', 'checked', 'unverified', 'saved'].includes(state.phase) ? 'done'
        : state.phase === 'waiting' ? 'active' : 'idle',
    },
  ]
  const stages = [
    ['parse', '解析'],
    ['chunk', '分块'],
    ['vector', '向量'],
    ['keyword', '关键词'],
  ] as const
  for (const [key, label] of stages) {
    const s = doc?.stages?.[key]
    nodes.push({
      label,
      status: !s || s.status === 'pending' ? 'idle'
        : s.status === 'completed' || s.status === 'skipped' ? 'done'
          : s.status === 'failed' ? 'failed' : 'active',
    })
  }
  return nodes
})

const uploadMessage = computed(() => {
  switch (upload.value?.phase) {
    case 'sending': return '正在传输文件…'
    case 'waiting': return '文件传输已完成，正在等待服务器返回入库结果…'
    case 'checking': return '上传请求未正常完成，正在刷新列表确认文档状态…'
    case 'unverified': return '列表刷新失败，暂时无法确认文件是否保存。请重新检查列表后再决定是否重传。'
    case 'checked':
      return uploadDocuments.value.length
        ? '刷新后发现新出现的同名同大小文档。请打开详情核对状态，入库失败时可从失败阶段继续。'
        : '刷新后暂未发现对应的新文档。可再次检查列表，确认没有记录后重新上传。'
    case 'saved':
      return '服务器已保存文件。请查看入库状态，入库失败时可从失败阶段继续。'
    default: return ''
  }
})

let active = true
let listRequest = 0
let loadRequest = 0
let pollTimer: ReturnType<typeof setTimeout> | null = null
const POLL_MS = 2000
const POLL_MAX = 15
let pollCount = 0

function triggerUpload() {
  if (!uploadBusy.value && !loading.value) uploadRef.value?.$el?.querySelector('input')?.click()
}

async function refreshDocuments(target: number) {
  const request = ++listRequest
  const list = await documentApi.list(target)
  if (active && target === kbId.value && request === listRequest) docs.value = list
}

function stopPoll() {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

function schedulePoll() {
  stopPoll()
  if (!active || !docs.value.some(doc => doc.ingestionStatus === 'processing') || pollCount >= POLL_MAX) return
  const target = kbId.value
  pollTimer = setTimeout(async () => {
    pollTimer = null
    pollCount += 1
    try {
      await refreshDocuments(target)
    } catch {
      /* 下一轮继续检查入库状态。 */
    }
    if (target === kbId.value) schedulePoll()
  }, POLL_MS)
}

async function load() {
  const target = kbId.value
  const request = ++loadRequest
  loading.value = true
  try {
    const [, kbInfo] = await Promise.all([refreshDocuments(target), knowledgeApi.detail(target)])
    if (!active || request !== loadRequest) return
    kb.value = kbInfo
    pollCount = 0
    schedulePoll()
  } finally {
    if (request === loadRequest) loading.value = false
  }
}

function isCurrentUpload(attempt: UploadAttempt) {
  return active && upload.value?.attempt === attempt
}

async function checkUpload(attempt: UploadAttempt) {
  upload.value = { phase: 'checking', attempt }
  try {
    await refreshDocuments(attempt.kbId)
  } catch {
    if (isCurrentUpload(attempt)) upload.value = { phase: 'unverified', attempt }
    return
  }
  if (!isCurrentUpload(attempt)) return
  upload.value = { phase: 'checked', attempt }
  pollCount = 0
  schedulePoll()
}

function customUpload({ file }: UploadRequestOptions) {
  return runUpload(file)
}

async function runUpload(file: File) {
  if (uploadBusy.value || loading.value) return
  const attempt: UploadAttempt = {
    kbId: kbId.value,
    name: file.name,
    size: file.size,
    priorDocIds: new Set(docs.value.map(doc => doc.docId)),
  }
  upload.value = { phase: 'sending', attempt, percent: null }

  let doc: DocDetail
  try {
    doc = await documentApi.upload(attempt.kbId, file, {
      onProgress(percent) {
        if (!isCurrentUpload(attempt) || upload.value?.phase !== 'sending') return
        upload.value = percent === 100
          ? { phase: 'waiting', attempt }
          : { phase: 'sending', attempt, percent }
      },
    })
  } catch (error) {
    if (isCurrentUpload(attempt)) await checkUpload(attempt)
    throw error
  }

  if (!isCurrentUpload(attempt)) return
  docs.value = [doc, ...docs.value.filter(item => item.docId !== doc.docId)]
  if (doc.ingestionStatus === 'ready') {
    ElMessage.success('入库完成')
    upload.value = null
  } else {
    upload.value = { phase: 'saved', attempt, docId: doc.docId }
  }
  try {
    await load()
  } catch {
    /* 请求层提示刷新失败，上传结果已经由服务器确认。 */
  }
}

function view(doc: DocItem) {
  router.push(`/knowledge/${kbId.value}/documents/${doc.docId}`)
}

async function remove(doc: DocItem) {
  await ElMessageBox.confirm(`确定删除文档「${doc.title}」吗？关联向量将异步清理。`, '删除确认', {
    type: 'warning',
  })
  await documentApi.remove(kbId.value, doc.docId)
  ElMessage.success('已删除')
  load()
}

async function removeMany(items: DocItem[]) {
  if (!items.length) return
  await ElMessageBox.confirm(`确定删除选中的 ${items.length} 篇文档吗？关联向量将异步清理。`, '删除确认', {
    type: 'warning',
  })
  for (const doc of items) {
    await documentApi.remove(kbId.value, doc.docId)
  }
  ElMessage.success('已删除')
  load()
}

function showResult(doc: DocItem) {
  if (doc.ingestionStatus === 'ready') ElMessage.success('入库完成')
  else if (doc.ingestionStatus === 'failed') ElMessage.warning('文件已保存，部分阶段失败，请查看详情并重试')
  else ElMessage.info('处理尚未完成，请查看阶段状态')
}

async function retry(doc: DocItem) {
  try {
    showResult(await documentApi.retry(kbId.value, doc.docId))
  } finally {
    await load()
  }
}

async function reindex(doc: DocItem) {
  await ElMessageBox.confirm('重新解析将撤销当前就绪状态，并替换旧分块和索引。失败后可从对应阶段重试。', '重新解析', { type: 'warning' })
  try {
    showResult(await documentApi.reparse(kbId.value, doc.docId, true))
  } finally {
    await load()
  }
}

async function download(doc: DocItem) {
  try {
    const detail = await documentApi.detail(kbId.value, doc.docId)
    const text = detail.fullContent || ''
    if (!text) {
      ElMessage.warning('这篇文档还没有可下载的解析内容')
      return
    }
    const name = detail.file?.originalName || `${doc.title}.${doc.docType || 'txt'}`
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = window.document.createElement('a')
    a.href = url
    a.download = name
    a.click()
    URL.revokeObjectURL(url)
  } catch {
    ElMessage.error('下载失败')
  }
}

watch(kbId, () => {
  stopPoll()
  upload.value = null
  docs.value = []
  kb.value = null
  void load().catch(() => { /* 请求层已提示加载错误。 */ })
}, { immediate: true })

onUnmounted(() => {
  active = false
  stopPoll()
})
</script>

<template>
  <div class="docs-page">
    <header class="docs-hero">
      <div class="docs-hero__copy">
        <nav class="docs-crumb">
          <button type="button" @click="router.push('/knowledge')">知识库管理</button>
          <span>/</span>
          <b>{{ kb?.name || '知识库' }}</b>
        </nav>
        <h1>{{ kb?.name || `知识库 ${kbId}` }}</h1>
        <p class="docs-hero__meta">文档管理 · {{ docs.length }} 篇</p>
        <p class="docs-hero__desc">
          {{ kb?.description || '为你的智能体提供知识支持，构建专业的知识库' }}
        </p>
      </div>
      <div class="docs-art" aria-hidden="true">
        <HoloDocument compact />
      </div>
    </header>

    <div v-if="upload" class="docs-upload">
      <p class="break-words font-medium">{{ upload.attempt.name }}</p>
      <p role="status">{{ uploadMessage }}</p>
      <el-progress
        v-if="upload.phase === 'sending' || upload.phase === 'waiting'"
        :percentage="upload.phase === 'sending' ? upload.percent ?? 0 : 100"
        :show-text="upload.phase === 'sending' && upload.percent !== null"
        :indeterminate="upload.phase !== 'sending' || upload.percent === null"
      />
      <div v-if="uploadPipeline.length" class="pipeline upload-pipeline">
        <template v-for="(node, i) in uploadPipeline" :key="node.label">
          <span v-if="i" class="pipeline__link" :class="{ 'is-done': node.status === 'done' }" />
          <span
            class="pipeline__node"
            :class="{ 'is-active': node.status === 'active', 'is-done': node.status === 'done', 'is-failed': node.status === 'failed' }"
          >
            <i class="pipeline__dot" />{{ node.label }}
          </span>
        </template>
      </div>
      <div v-if="!uploadBusy" class="flex flex-wrap gap-x-4 gap-y-2">
        <el-button
          v-for="doc in uploadDocuments"
          :key="doc.docId"
          class="!ml-0"
          link
          type="primary"
          @click="view(doc)"
        >
          查看文档{{ uploadDocuments.length > 1 ? ' #' + doc.docId : '' }} · {{ ingestionLabel[doc.ingestionStatus] }}
        </el-button>
        <el-button
          v-if="upload.phase === 'checked' || upload.phase === 'unverified'"
          class="!ml-0"
          link
          type="primary"
          @click="checkUpload(upload.attempt)"
        >
          重新检查列表
        </el-button>
      </div>
    </div>

    <DocumentList
      :docs="docs"
      :loading="loading"
      :upload-busy="uploadBusy || loading"
      :kb-id="kbId"
      @view="view"
      @delete="remove"
      @delete-many="removeMany"
      @reindex="reindex"
      @retry="retry"
      @upload="triggerUpload"
      @download="download"
    />

    <section class="docs-foot">
      <div class="docs-foot__item">
        <i>📚</i>
        <div>
          <b>知识库</b>
          <p>构建专属知识库，支持多种文件格式</p>
        </div>
      </div>
      <div class="docs-foot__item">
        <i>◎</i>
        <div>
          <b>向量化</b>
          <p>智能分块和向量化处理</p>
        </div>
      </div>
      <div class="docs-foot__item">
        <i>✦</i>
        <div>
          <b>检索增强</b>
          <p>语义检索与混合检索</p>
        </div>
      </div>
      <div class="docs-foot__item">
        <i>💬</i>
        <div>
          <b>智能问答</b>
          <p>基于知识库的准确问答</p>
        </div>
      </div>
      <span class="docs-foot__sign">更智能的知识管理</span>
    </section>

    <el-upload
      ref="uploadRef"
      class="!hidden"
      :show-file-list="false"
      :http-request="customUpload"
      :disabled="uploadBusy || loading"
      accept=".pdf,.md,.markdown,.txt"
    >
      <button />
    </el-upload>
  </div>
</template>
