<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Lock, User, View, Hide } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { ElMessage } from 'element-plus'
import BrandMark from '@/components/Common/BrandMark.vue'
import GlassStack from '@/components/Visual/GlassStack.vue'
import { usePagePointer, useMagnetic } from '@/hooks/useMouseMotion'

const user = useUserStore()
const route = useRoute()
const router = useRouter()
const { root, onMove } = usePagePointer()
const mag = useMagnetic(0.18)

const REMEMBER_KEY = 'ai_kb_remember_username'
const form = reactive({
  username: localStorage.getItem(REMEMBER_KEY) ?? '',
  password: '',
  remember: !!localStorage.getItem(REMEMBER_KEY),
})
const loading = ref(false)
const showPwd = ref(false)

async function onSubmit() {
  if (loading.value) return
  const username = form.username.trim()
  if (!username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    const session = await user.login(username, form.password)
    if (form.remember) localStorage.setItem(REMEMBER_KEY, session.user.username)
    else localStorage.removeItem(REMEMBER_KEY)
    ElMessage.success('登录成功')
    router.push((route.query.redirect as string) || '/home')
  } catch {
    /* 错误已在拦截器提示 */
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div ref="root" class="login-page" @pointermove="onMove">
    <header class="login-top">
      <div class="flex items-center gap-2.5">
        <BrandMark size="sm" />
        <div>
          <p class="text-[14px] font-semibold tracking-tight text-ink-900">AI 知识库</p>
          <p class="text-[11px] text-ink-400">让知识触手可及</p>
        </div>
      </div>
      <p class="hidden text-[12px] tracking-[0.18em] text-ink-400 sm:block">探索 · 连接 · 创造更大的价值</p>
    </header>

    <div class="login-grid">
      <section class="login-copy">
        <div class="login-badge">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M5 12h3l2-7 4 14 2-7h3" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          智能 · 高效 · 专业
        </div>
        <h1 class="login-copy__title">
          AI 驱动的<span>知识管理平台</span>
        </h1>
        <p class="login-copy__desc">
          整合多源知识，构建专属知识库，让信息检索更智能，让知识管理更简单。
        </p>
        <ul class="login-feats">
          <li>
            <span class="login-feats__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path d="M7 3.5h7.2L19 8.2V20a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 6 20V5a1.5 1.5 0 0 1 1-1.5Z" />
                <path d="M14 3.5V8h4.5M8.5 12h7M8.5 16h5" stroke-linecap="round" />
              </svg>
            </span>
            <div>
              <b>多源接入</b>
              <p>支持多种文档格式</p>
            </div>
          </li>
          <li>
            <span class="login-feats__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <circle cx="11" cy="11" r="6.5" />
                <path d="M16 16.5 20 20.5" stroke-linecap="round" />
              </svg>
            </span>
            <div>
              <b>智能检索</b>
              <p>语义理解，精准匹配</p>
            </div>
          </li>
          <li>
            <span class="login-feats__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path
                  d="M12 3.5 13.4 8h4.7L15 11.1 16.5 16 12 13.2 7.5 16 9 11.1 5.9 8h4.7L12 3.5Z"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
            <div>
              <b>AI 助手</b>
              <p>知识问答，深度思考</p>
            </div>
          </li>
        </ul>
        <GlassStack class="mt-6 hidden lg:block" />
      </section>

      <form class="login-card" @submit.prevent="onSubmit">
        <div class="mb-6 flex flex-col items-center text-center">
          <BrandMark size="lg" />
          <h2 class="mt-3 text-[1.25rem] font-semibold tracking-tight text-ink-900">AI 知识库</h2>
          <p class="mt-1 text-[13px] text-ink-400">欢迎回来，请登录您的账号</p>
        </div>

        <label class="login-field">
          <el-icon><User /></el-icon>
          <input v-model="form.username" type="text" placeholder="请输入用户名" autocomplete="username" aria-label="用户名" />
        </label>
        <label class="login-field">
          <el-icon><Lock /></el-icon>
          <input
            v-model="form.password"
            :type="showPwd ? 'text' : 'password'"
            placeholder="请输入密码"
            autocomplete="current-password"
          />
          <button
            class="login-eye"
            type="button"
            :aria-label="showPwd ? '隐藏密码' : '显示密码'"
            @click="showPwd = !showPwd"
          >
            <el-icon><Hide v-if="showPwd" /><View v-else /></el-icon>
          </button>
        </label>
        <div class="mb-4 flex items-center text-[12px] text-ink-500">
          <label class="inline-flex cursor-pointer items-center gap-1.5">
            <input v-model="form.remember" type="checkbox" class="accent-brand-600" />
            记住账号
          </label>
        </div>

        <button
          class="login-submit btn-shine"
          type="submit"
          :disabled="loading"
          @pointermove="mag.onMove"
          @pointerleave="mag.onLeave"
        >
          {{ loading ? '登录中…' : '登录 →' }}
        </button>

        <!-- 注册入口仅作呈现，后续接入注册页 -->
        <p class="mt-6 text-center text-[12px] text-ink-400">
          还没有账号？
          <button type="button" class="login-register">立即注册</button>
        </p>
      </form>
    </div>
  </div>
</template>
