<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Star, Document, MoreFilled } from '@element-plus/icons-vue'
import { useFavoritesStore } from '@/stores/favorites'
import { useKnowledgeStore } from '@/stores/knowledge'
import { useUserStore } from '@/stores/user'
import { useHighlight } from '@/hooks/useHighlight'
import { formatChunkSummary, formatDate } from '@/utils/format'
import type { SearchHit } from '@/types'

const props = withDefaults(
  defineProps<{ hit: SearchHit; query: string; layout?: 'list' | 'grid' }>(),
  { layout: 'list' },
)
const router = useRouter()
const favorites = useFavoritesStore()
const user = useUserStore()
const knowledge = useKnowledgeStore()
const { highlight: hl } = useHighlight()

const faved = computed(() => favorites.has(props.hit.chunkId))
const kbName = computed(() => knowledge.getKbName(props.hit.kbId))
const displayName = computed(() => props.hit.docName || props.hit.docTitle)
const summary = computed(() => formatChunkSummary(props.hit.content) || '暂无预览')
const ext = computed(() => (props.hit.fileType || '').toUpperCase() || 'FILE')
const iconTone = computed(() => {
  const t = props.hit.fileType
  if (t === 'pdf') return 'is-pdf'
  if (t === 'docx' || t === 'doc') return 'is-doc'
  if (t === 'txt') return 'is-txt'
  return 'is-md'
})

function toggleFav(e: Event) {
  e.stopPropagation()
  favorites.toggle({
    chunkId: props.hit.chunkId,
    docId: props.hit.docId,
    kbId: props.hit.kbId,
    docTitle: props.hit.docTitle,
  })
}

function goDetail() {
  router.push(`/knowledge/${props.hit.kbId}/documents/${props.hit.docId}`)
}

function onCommand(cmd: string) {
  if (cmd === 'open') goDetail()
}
</script>

<template>
  <article class="doc-card" :class="{ 'is-grid': layout === 'grid' }" @click="goDetail">
    <span class="doc-card__icon" :class="iconTone">
      <el-icon><Document /></el-icon>
    </span>
    <div class="doc-card__body">
      <div class="doc-card__title-row">
        <h3 class="doc-card__name" v-html="hl(displayName, query)" />
        <span class="doc-card__ext">{{ ext }}</span>
      </div>
      <p class="doc-card__meta">
        <template v-if="kbName">来自{{ kbName }}</template>
        <template v-if="hit.updatedAt">
          <i />
          {{ formatDate(hit.updatedAt) }}
        </template>
      </p>
      <p class="doc-card__summary">{{ summary }}</p>
    </div>
    <div class="doc-card__actions" @click.stop>
      <button
        class="icon-btn"
        :class="faved ? '!text-amber-500' : ''"
        type="button"
        :aria-label="faved ? '取消收藏' : '收藏'"
        :disabled="user.accountId === null"
        @click="toggleFav"
      >
        <el-icon><Star /></el-icon>
      </button>
      <el-dropdown trigger="click" @command="onCommand">
        <button class="icon-btn" type="button" aria-label="更多">
          <el-icon><MoreFilled /></el-icon>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="open">查看文档</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </article>
</template>

<style scoped>
.doc-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid rgba(128, 158, 255, 0.18);
  border-radius: 16px;
  background: rgba(14, 28, 68, 0.5);
  cursor: pointer;
  transition:
    box-shadow 180ms ease,
    border-color 180ms ease,
    transform 180ms ease;
}
.doc-card:hover {
  border-color: rgba(150, 170, 255, 0.5);
  box-shadow: 0 10px 28px rgba(102, 85, 255, 0.22), 0 0 0 1px rgba(102, 85, 255, 0.1);
  transform: translateY(-1px);
}
.doc-card__icon {
  display: flex;
  height: 40px;
  width: 40px;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  color: #7ca8ff;
  background: rgba(0, 200, 255, 0.12);
}
.doc-card__icon.is-pdf {
  color: #fb7185;
  background: rgba(251, 113, 133, 0.12);
}
.doc-card__icon.is-doc {
  color: #7ca8ff;
  background: rgba(0, 200, 255, 0.12);
}
.doc-card__icon.is-txt {
  color: #94a3b8;
  background: rgba(120, 145, 255, 0.1);
}
.doc-card__body {
  min-width: 0;
  flex: 1;
}
.doc-card__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.doc-card__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 650;
  color: #f1f5ff;
}
.doc-card__ext {
  flex-shrink: 0;
  border-radius: 6px;
  padding: 1px 6px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: #7ca8ff;
  background: rgba(0, 200, 255, 0.12);
}
.doc-card__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 4px;
  font-size: 12px;
  color: #94a3b8;
}
.doc-card__meta i {
  display: inline-block;
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: #5f6e92;
}
.doc-card__summary {
  display: -webkit-box;
  margin-top: 6px;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-size: 12.5px;
  line-height: 1.55;
  color: #94a3b8;
}
.doc-card__actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 2px;
}
.doc-card.is-grid {
  flex-direction: column;
  min-height: 168px;
}
.doc-card.is-grid .doc-card__actions {
  position: absolute;
  top: 10px;
  right: 10px;
}
.doc-card.is-grid {
  position: relative;
  padding-top: 16px;
}
</style>
