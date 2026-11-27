<script setup lang="ts">
/** 纯装饰的 AI 助手形象：不承载业务数据，不接收交互。 */
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })
</script>

<template>
  <div class="ai-mascot" :class="{ 'ai-mascot--compact': compact }" aria-hidden="true">
    <span class="ai-mascot__halo" />
    <span class="ai-mascot__orbit" />
    <svg viewBox="0 0 120 120" fill="none">
      <defs>
        <linearGradient id="mascot-shell" x1="18" y1="22" x2="98" y2="104" gradientUnits="userSpaceOnUse">
          <stop stop-color="#8b7dff" />
          <stop offset="0.52" stop-color="#6655ff" />
          <stop offset="1" stop-color="#00c8ff" />
        </linearGradient>
        <linearGradient id="mascot-face" x1="28" y1="36" x2="92" y2="92" gradientUnits="userSpaceOnUse">
          <stop stop-color="#122252" />
          <stop offset="1" stop-color="#081333" />
        </linearGradient>
        <radialGradient id="mascot-eye" cx="0" cy="0" r="1" gradientTransform="translate(0 0) rotate(90) scale(1)">
          <stop stop-color="#e9fdff" />
          <stop offset="0.45" stop-color="#7ce9ff" />
          <stop offset="1" stop-color="#00c8ff" />
        </radialGradient>
        <filter id="mascot-glow" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="4" result="blur" />
          <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <path d="M60 12v12" stroke="#7ce9ff" stroke-width="2.5" stroke-linecap="round" />
      <circle cx="60" cy="10" r="4.5" fill="#00c8ff" filter="url(#mascot-glow)" />
      <rect x="20" y="28" width="80" height="64" rx="26" fill="url(#mascot-shell)" />
      <rect x="25" y="33" width="70" height="54" rx="22" fill="url(#mascot-face)" />
      <path d="M28 44c8-12 22-16 32-16" stroke="rgba(255,255,255,.5)" stroke-width="2" stroke-linecap="round" />
      <ellipse cx="45" cy="58" rx="8" ry="10" fill="url(#mascot-eye)" filter="url(#mascot-glow)" />
      <ellipse cx="75" cy="58" rx="8" ry="10" fill="url(#mascot-eye)" filter="url(#mascot-glow)" />
      <path d="M52 76c4 4 12 4 16 0" stroke="#9fe8ff" stroke-width="2.6" stroke-linecap="round" />
      <rect x="14" y="52" width="7" height="18" rx="3.5" fill="#8b7dff" />
      <rect x="99" y="52" width="7" height="18" rx="3.5" fill="#00c8ff" />
      <path d="M34 96h52" stroke="rgba(140,170,255,.35)" stroke-width="2" stroke-linecap="round" />
    </svg>
    <span class="ai-mascot__spark ai-mascot__spark--a" />
    <span class="ai-mascot__spark ai-mascot__spark--b" />
    <span class="ai-mascot__spark ai-mascot__spark--c" />
  </div>
</template>

<style scoped>
.ai-mascot {
  position: relative;
  width: 120px;
  height: 120px;
  flex-shrink: 0;
  animation: mascot-float 6s ease-in-out infinite;
}
.ai-mascot svg { position: relative; z-index: 2; width: 100%; height: 100%; display: block; }
.ai-mascot__halo {
  position: absolute;
  left: 8%; right: 8%; bottom: 2%;
  height: 24px;
  border-radius: 50%;
  background: radial-gradient(ellipse, rgba(0, 200, 255, 0.55), rgba(102, 85, 255, 0.2) 45%, transparent 72%);
  filter: blur(8px);
}
.ai-mascot__orbit {
  position: absolute;
  left: 4%; right: 4%; top: 36%;
  height: 38px;
  border: 1px solid rgba(0, 200, 255, 0.42);
  border-radius: 50%;
  box-shadow: 0 0 18px rgba(0, 200, 255, 0.24), inset 0 0 12px rgba(102, 85, 255, 0.24);
  transform: rotateX(66deg);
  animation: mascot-orbit 12s linear infinite;
}
.ai-mascot__spark {
  position: absolute;
  z-index: 3;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #7ce9ff;
  box-shadow: 0 0 10px 2px rgba(0, 200, 255, 0.65);
}
.ai-mascot__spark--a { left: 10%; top: 22%; }
.ai-mascot__spark--b { right: 8%; top: 46%; background: #b9a6ff; box-shadow: 0 0 10px 2px rgba(168, 85, 247, 0.6); }
.ai-mascot__spark--c { left: 30%; bottom: 8%; }
.ai-mascot--compact { width: 46px; height: 46px; }
.ai-mascot--compact .ai-mascot__spark { width: 3px; height: 3px; }
@keyframes mascot-float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-7px); }
}
@keyframes mascot-orbit {
  from { transform: rotateX(66deg) rotateZ(0deg); }
  to { transform: rotateX(66deg) rotateZ(360deg); }
}
</style>
