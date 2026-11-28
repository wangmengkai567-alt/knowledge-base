<script setup lang="ts">
/** 全息悬浮文档：纯装饰视觉，不承载业务数据、不接收交互。 */
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })
</script>

<template>
  <div class="holo-stage" :class="{ 'holo-stage--compact': compact }" aria-hidden="true">
    <div class="holo-aura" />
    <div class="holo-core" />
    <div class="holo-beam" />

    <div class="holo-ring holo-ring--a"><i class="holo-arc" /></div>
    <div class="holo-ring holo-ring--b" />
    <div class="holo-ring holo-ring--c" />
    <div class="holo-pedestal" />

    <span class="holo-link holo-link--a" />
    <span class="holo-link holo-link--b" />
    <span class="holo-link holo-link--c" />
    <span class="holo-link holo-link--d" />

    <div class="holo-layer holo-layer--main">
      <div class="holo-doc holo-doc--main">
        <span class="holo-doc__scan" />
        <div class="holo-doc__head">
          <span class="holo-doc__logo">AI</span>
          <span class="holo-doc__bars"><i /><i /><i /></span>
          <span class="holo-doc__live" />
        </div>
        <div class="holo-doc__tag">RAG · 1024d</div>
        <div class="holo-doc__lines">
          <i /><i /><i /><i /><i />
        </div>
        <div class="holo-doc__chart">
          <span /><span /><span /><span /><span /><span /><span /><span />
        </div>
        <div class="holo-doc__footer"><i /><i /></div>
      </div>
    </div>

    <div class="holo-layer holo-layer--code">
      <div class="holo-doc holo-doc--mini holo-doc--left">
        <span class="holo-doc__mini-icon">&lt;/&gt;</span>
        <span class="holo-doc__mini-dot" />
        <i /><i /><i />
      </div>
    </div>

    <div class="holo-layer holo-layer--list">
      <div class="holo-doc holo-doc--mini holo-doc--right">
        <span class="holo-doc__mini-icon">▤</span>
        <i /><i />
      </div>
    </div>

    <div class="holo-layer holo-layer--violet">
      <div class="holo-doc holo-doc--mini holo-doc--top holo-doc--violet">
        <span class="holo-doc__mini-icon">◇</span>
        <i /><i /><i />
      </div>
    </div>

    <div class="holo-layer holo-layer--cyan">
      <div class="holo-doc holo-doc--mini holo-doc--bottom holo-doc--cyan">
        <span class="holo-doc__mini-icon">▦</span>
        <i /><i />
      </div>
    </div>

    <div class="holo-layer holo-layer--mint">
      <div class="holo-doc holo-doc--mini holo-doc--bottom-right holo-doc--mint">
        <span class="holo-doc__mini-icon">⌘</span>
        <i /><i />
      </div>
    </div>

    <span class="holo-spark holo-spark--1" />
    <span class="holo-spark holo-spark--2" />
    <span class="holo-spark holo-spark--3" />
    <span class="holo-spark holo-spark--4" />
    <span class="holo-spark holo-spark--5" />
  </div>
</template>

<style scoped>
.holo-stage {
  position: relative;
  width: 360px;
  height: 320px;
  perspective: 1000px;
  transform-style: preserve-3d;
}
.holo-stage--compact {
  width: 360px;
  height: 300px;
  /* zoom 会同时缩小布局盒，避免 transform 缩放后仍按原尺寸被容器裁切 */
  zoom: 0.38;
  transform: none;
}

/* ── 能量场 ─────────────────────────────── */
.holo-aura {
  position: absolute;
  inset: 6% 2%;
  border-radius: 50%;
  background:
    radial-gradient(ellipse at 50% 45%, rgba(120, 160, 255, 0.34), transparent 55%),
    radial-gradient(ellipse at 60% 70%, rgba(0, 200, 255, 0.22), transparent 62%);
  filter: blur(28px);
  animation: aura-breathe 8s ease-in-out infinite;
}
.holo-core {
  position: absolute;
  left: 50%;
  top: 52%;
  width: 130px;
  height: 130px;
  margin: -65px 0 0 -65px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(190, 235, 255, 0.75), rgba(0, 200, 255, 0.28) 28%, rgba(102, 85, 255, 0.16) 52%, transparent 72%);
  filter: blur(10px);
  animation: core-pulse 5s ease-in-out infinite;
}
.holo-beam {
  position: absolute;
  left: 50%;
  top: 8%;
  width: 120px;
  height: 78%;
  margin-left: -60px;
  background: linear-gradient(180deg, transparent, rgba(0, 200, 255, 0.18) 38%, rgba(102, 85, 255, 0.12) 62%, transparent);
  filter: blur(18px);
  transform: rotate(-4deg);
  animation: beam-sway 9s ease-in-out infinite;
}
.holo-pedestal {
  position: absolute;
  left: 8%;
  right: 8%;
  bottom: 4%;
  height: 72px;
  border-radius: 50%;
  background: radial-gradient(ellipse at 50% 58%, rgba(215, 248, 255, 0.85), rgba(0, 200, 255, 0.42) 24%, rgba(102, 85, 255, 0.3) 48%, transparent 74%);
  filter: blur(6px);
  animation: pedestal-pulse 6s ease-in-out infinite;
}

/* ── 轨道 ─────────────────────────────── */
.holo-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  border-radius: 50%;
  border: 1px solid rgba(130, 205, 255, 0.32);
  box-shadow: 0 0 22px rgba(0, 200, 255, 0.14), inset 0 0 24px rgba(102, 85, 255, 0.12);
  transform-style: preserve-3d;
}
.holo-ring--a {
  width: 320px;
  height: 320px;
  margin: -160px 0 0 -160px;
  animation: ring-a 24s linear infinite;
}
.holo-ring--b {
  width: 258px;
  height: 258px;
  margin: -129px 0 0 -129px;
  border-color: rgba(168, 85, 247, 0.28);
  animation: ring-b 32s linear infinite reverse;
}
.holo-ring--c {
  width: 196px;
  height: 196px;
  margin: -98px 0 0 -98px;
  border-color: rgba(34, 211, 238, 0.26);
  animation: ring-c 19s linear infinite;
}
.holo-arc {
  position: absolute;
  inset: -2px;
  border-radius: 50%;
  background: conic-gradient(from 0deg, transparent 0 68%, rgba(0, 200, 255, 0.7) 82%, rgba(190, 230, 255, 0.95) 86%, transparent 91% 100%);
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2px));
  mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2px));
  animation: arc-spin 8s linear infinite;
}

/* ── 连接线 ───────────────────────────── */
.holo-link {
  position: absolute;
  height: 1px;
  transform-origin: left center;
  opacity: 0.65;
  background: linear-gradient(90deg, rgba(0, 200, 255, 0.8), rgba(168, 85, 247, 0.1));
  box-shadow: 0 0 8px rgba(0, 200, 255, 0.35);
}
.holo-link::after {
  content: '';
  position: absolute;
  right: -2px;
  top: -2px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #8be9ff;
  box-shadow: 0 0 10px 3px rgba(0, 200, 255, 0.65);
  animation: link-blink 3s ease-in-out infinite;
}
.holo-link--a { left: 19%; top: 38%; width: 34px; transform: rotate(-18deg); }
.holo-link--b { right: 18%; top: 47%; width: 34px; transform: rotate(162deg); }
.holo-link--c { left: 23%; bottom: 28%; width: 34px; transform: rotate(18deg); }
.holo-link--d { right: 23%; bottom: 28%; width: 34px; transform: rotate(162deg); }

/* ── 分层漂移容器 ─────────────────────── */
.holo-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  transform-style: preserve-3d;
}
.holo-layer--main {
  animation: drift-main 9s cubic-bezier(0.45, 0, 0.55, 1) infinite;
  translate: calc(var(--px, 0) * -3px) calc(var(--py, 0) * -2px);
}
.holo-layer--code {
  animation: drift-code 11s cubic-bezier(0.4, 0, 0.6, 1) infinite;
  translate: calc(var(--px, 0) * 6px) calc(var(--py, 0) * 4px);
}
.holo-layer--list {
  animation: drift-list 13s cubic-bezier(0.4, 0, 0.6, 1) infinite;
  translate: calc(var(--px, 0) * 7px) calc(var(--py, 0) * -4px);
}
.holo-layer--violet {
  animation: drift-violet 10s cubic-bezier(0.45, 0, 0.55, 1) infinite;
  translate: calc(var(--px, 0) * -5px) calc(var(--py, 0) * 6px);
}
.holo-layer--cyan {
  animation: drift-cyan 12s cubic-bezier(0.4, 0, 0.6, 1) infinite;
  translate: calc(var(--px, 0) * 4px) calc(var(--py, 0) * 7px);
}
.holo-layer--mint {
  animation: drift-mint 14s cubic-bezier(0.45, 0, 0.55, 1) infinite;
  translate: calc(var(--px, 0) * -7px) calc(var(--py, 0) * -4px);
}

/* ── 玻璃面板 ─────────────────────────── */
.holo-doc {
  position: absolute;
  overflow: hidden;
  animation: none !important;
  border: 1px solid rgba(175, 215, 255, 0.46) !important;
  background:
    linear-gradient(145deg, rgba(150, 180, 255, 0.3), rgba(24, 48, 108, 0.5) 46%, rgba(10, 24, 70, 0.62)),
    repeating-linear-gradient(180deg, transparent 0 15px, rgba(170, 205, 255, 0.05) 15px 16px) !important;
  backdrop-filter: blur(18px) saturate(165%);
  -webkit-backdrop-filter: blur(18px) saturate(165%);
  box-shadow:
    0 22px 52px rgba(0, 8, 40, 0.42),
    0 0 34px rgba(102, 85, 255, 0.24),
    inset 0 1px 0 rgba(240, 248, 255, 0.42),
    inset 0 -20px 32px rgba(0, 200, 255, 0.07) !important;
}
.holo-doc::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  pointer-events: none;
  background: linear-gradient(115deg, transparent 18%, rgba(255, 255, 255, 0.22) 44%, transparent 64%);
  transform: translateX(-130%);
  animation: sheen 9s ease-in-out infinite;
}
.holo-doc--main {
  width: 168px;
  height: 180px;
  left: 50%;
  top: 50%;
  margin: -90px 0 0 -84px;
  padding: 15px;
  border-color: rgba(195, 225, 255, 0.7) !important;
  box-shadow:
    0 28px 64px rgba(0, 8, 40, 0.48),
    0 0 52px rgba(102, 85, 255, 0.4),
    0 0 24px rgba(0, 200, 255, 0.28),
    inset 0 1px 0 rgba(240, 250, 255, 0.55) !important;
}
.holo-doc__scan {
  position: absolute;
  left: 0;
  right: 0;
  top: -30%;
  height: 38%;
  background: linear-gradient(180deg, transparent, rgba(0, 200, 255, 0.16) 60%, rgba(190, 240, 255, 0.5));
  filter: blur(1px);
  animation: scan 5.5s ease-in-out infinite;
}
.holo-doc__head { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.holo-doc__logo {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 10px;
  background: linear-gradient(145deg, #a99bff, #6655ff 60%, #00c8ff);
  color: #fff;
  font-size: 10px;
  font-weight: 800;
  box-shadow: 0 0 18px rgba(102, 85, 255, 0.6);
}
.holo-doc__bars { display: flex; flex-direction: column; gap: 4px; flex: 1; }
.holo-doc__bars i { height: 3px; border-radius: 99px; background: rgba(190, 215, 255, 0.48); }
.holo-doc__bars i:last-child { width: 60%; }
.holo-doc__live {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #6ee7b7;
  box-shadow: 0 0 10px 2px rgba(16, 185, 129, 0.7);
  animation: live-blink 2.4s ease-in-out infinite;
}
.holo-doc__tag {
  display: inline-flex;
  margin-bottom: 12px;
  padding: 3px 8px;
  border: 1px solid rgba(0, 200, 255, 0.3);
  border-radius: 99px;
  background: rgba(0, 200, 255, 0.08);
  color: #9fe8ff;
  font-size: 9px;
  letter-spacing: 0.04em;
}
.holo-doc__lines { display: flex; flex-direction: column; gap: 7px; }
.holo-doc__lines i {
  height: 5px;
  border-radius: 99px;
  background: linear-gradient(90deg, rgba(190, 215, 255, 0.5), rgba(190, 215, 255, 0.08));
}
.holo-doc__lines i:nth-child(2) { width: 88%; }
.holo-doc__lines i:nth-child(3) { width: 70%; }
.holo-doc__lines i:nth-child(4) { width: 92%; }
.holo-doc__lines i:nth-child(5) { width: 54%; }
.holo-doc__chart {
  position: absolute;
  left: 15px;
  right: 15px;
  bottom: 26px;
  height: 48px;
  display: flex;
  align-items: flex-end;
  gap: 5px;
  opacity: 0.9;
}
.holo-doc__chart span {
  position: relative;
  flex: 1;
  border-radius: 3px 3px 0 0;
  background: linear-gradient(180deg, rgba(0, 200, 255, 0.85), rgba(102, 85, 255, 0.12));
  animation: chart-wave 3.6s ease-in-out infinite;
}
.holo-doc__chart span::before {
  content: '';
  position: absolute;
  left: 0; right: 0; top: 0;
  height: 2px;
  border-radius: 99px;
  background: #9fe8ff;
  box-shadow: 0 0 8px rgba(0, 200, 255, 0.9);
}
.holo-doc__chart span:nth-child(1) { height: 42%; animation-delay: -0.2s; }
.holo-doc__chart span:nth-child(2) { height: 68%; animation-delay: -0.7s; }
.holo-doc__chart span:nth-child(3) { height: 36%; animation-delay: -1.2s; }
.holo-doc__chart span:nth-child(4) { height: 86%; animation-delay: -1.7s; }
.holo-doc__chart span:nth-child(5) { height: 54%; animation-delay: -2.2s; }
.holo-doc__chart span:nth-child(6) { height: 76%; animation-delay: -2.7s; }
.holo-doc__chart span:nth-child(7) { height: 46%; animation-delay: -3.1s; }
.holo-doc__chart span:nth-child(8) { height: 64%; animation-delay: -3.5s; }
.holo-doc__footer { position: absolute; left: 15px; right: 15px; bottom: 12px; display: flex; gap: 8px; }
.holo-doc__footer i { height: 3px; border-radius: 99px; background: rgba(160, 195, 255, 0.35); }
.holo-doc__footer i:first-child { width: 30%; }
.holo-doc__footer i:last-child { width: 18%; }

/* 小面板 */
.holo-doc--mini { width: 66px; height: 78px; padding: 10px; border-radius: 14px; }
.holo-doc--mini::after { animation-duration: 7s; }
.holo-doc__mini-icon {
  display: block;
  color: #b8d4ff;
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 10px;
  text-shadow: 0 0 12px rgba(0, 200, 255, 0.5);
}
.holo-doc__mini-dot {
  position: absolute;
  right: 10px;
  top: 12px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #6ee7b7;
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.8);
}
.holo-doc__mini i {
  display: block;
  height: 4px;
  border-radius: 99px;
  background: rgba(190, 215, 255, 0.35);
  margin-bottom: 7px;
}
.holo-doc__mini i:nth-last-child(2) { width: 82%; }
.holo-doc__mini i:last-child { width: 55%; }
.holo-doc--left { left: 1%; top: 33%; }
.holo-doc--right { right: 1%; top: 35%; }
.holo-doc--top { left: 42%; top: 1%; width: 66px; height: 58px; }
.holo-doc--top .holo-doc__mini-icon { margin-bottom: 4px; font-size: 13px; }
.holo-doc--top .holo-doc__mini i { height: 3px; margin-bottom: 4px; }
.holo-doc--bottom { left: 3%; bottom: 5%; width: 68px; height: 68px; }
.holo-doc--bottom-right { right: 3%; bottom: 5%; width: 68px; height: 68px; }
.holo-doc--violet {
  border-color: rgba(168, 85, 247, 0.55) !important;
  background: linear-gradient(145deg, rgba(150, 90, 230, 0.42), rgba(30, 18, 76, 0.62)) !important;
  box-shadow: 0 18px 38px rgba(0, 8, 40, 0.4), 0 0 30px rgba(168, 85, 247, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
}
.holo-doc--cyan {
  border-color: rgba(0, 200, 255, 0.52) !important;
  background: linear-gradient(145deg, rgba(20, 140, 200, 0.4), rgba(12, 40, 88, 0.64)) !important;
  box-shadow: 0 18px 38px rgba(0, 8, 40, 0.4), 0 0 30px rgba(0, 200, 255, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
}
.holo-doc--mint {
  border-color: rgba(45, 212, 191, 0.46) !important;
  background: linear-gradient(145deg, rgba(16, 140, 128, 0.36), rgba(12, 40, 76, 0.64)) !important;
  box-shadow: 0 18px 38px rgba(0, 8, 40, 0.4), 0 0 28px rgba(45, 212, 191, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.38) !important;
}

/* ── 火花 ─────────────────────────────── */
.holo-spark {
  position: absolute;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #8be9ff;
  box-shadow: 0 0 12px 3px rgba(0, 200, 255, 0.6);
}
.holo-spark--1 { left: 13%; top: 21%; animation: spark-drift 7s ease-in-out infinite; }
.holo-spark--2 { right: 16%; top: 36%; animation: spark-drift 9s ease-in-out -2s infinite; }
.holo-spark--3 { left: 31%; bottom: 18%; animation: spark-drift 8s ease-in-out -4s infinite; }
.holo-spark--4 { right: 26%; bottom: 13%; animation: spark-drift 10s ease-in-out -1s infinite; }
.holo-spark--5 { left: 55%; top: 8%; animation: spark-drift 6.5s ease-in-out -3s infinite; }

/* ── 运动：每组不同的路径、时长与缓动，避免同步感 ── */
@keyframes drift-main {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(-0.5deg) rotateY(-3deg); }
  35% { transform: translate3d(4px, -7px, 12px) rotateZ(0.6deg) rotateY(2deg); }
  70% { transform: translate3d(-3px, -3px, 6px) rotateZ(0.1deg) rotateY(-1deg); }
}
@keyframes drift-code {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(-2deg) translateZ(-6px); }
  50% { transform: translate3d(7px, 5px, 8px) rotateZ(1deg) translateZ(6px); }
}
@keyframes drift-list {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(1deg) translateZ(2px); }
  45% { transform: translate3d(-6px, -7px, 10px) rotateZ(-2deg) translateZ(12px); }
}
@keyframes drift-violet {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(1deg) translateZ(-8px); }
  55% { transform: translate3d(5px, 6px, 4px) rotateZ(-1deg) translateZ(2px); }
}
@keyframes drift-cyan {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(-1deg) translateZ(4px); }
  50% { transform: translate3d(7px, -4px, 8px) rotateZ(2deg) translateZ(14px); }
}
@keyframes drift-mint {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(1deg) translateZ(-7px); }
  60% { transform: translate3d(-6px, 6px, 5px) rotateZ(-2deg) translateZ(2px); }
}
@keyframes aura-breathe {
  0%, 100% { opacity: 0.55; transform: scale(0.96); }
  50% { opacity: 0.95; transform: scale(1.06); }
}
@keyframes core-pulse {
  0%, 100% { opacity: 0.55; transform: scale(0.9); }
  50% { opacity: 1; transform: scale(1.1); }
}
@keyframes pedestal-pulse {
  0%, 100% { opacity: 0.6; transform: scaleX(0.94); }
  50% { opacity: 1; transform: scaleX(1.04); }
}
@keyframes beam-sway {
  0%, 100% { opacity: 0.4; transform: rotate(-5deg) translateX(-4px); }
  50% { opacity: 0.8; transform: rotate(3deg) translateX(5px); }
}
@keyframes ring-a {
  from { transform: rotateX(67deg) rotateZ(0deg); }
  to { transform: rotateX(67deg) rotateZ(360deg); }
}
@keyframes ring-b {
  from { transform: rotateX(68deg) rotateZ(0deg) scale(0.98); }
  to { transform: rotateX(68deg) rotateZ(-360deg) scale(0.98); }
}
@keyframes ring-c {
  from { transform: rotateX(64deg) rotateY(12deg) rotateZ(0deg); }
  to { transform: rotateX(64deg) rotateY(12deg) rotateZ(360deg); }
}
@keyframes arc-spin { to { transform: rotate(360deg); } }
@keyframes sheen {
  0%, 55% { transform: translateX(-130%); }
  85%, 100% { transform: translateX(130%); }
}
@keyframes scan {
  0% { transform: translateY(0); opacity: 0; }
  15% { opacity: 0.9; }
  80% { opacity: 0.8; }
  100% { transform: translateY(420%); opacity: 0; }
}
@keyframes chart-wave {
  0%, 100% { transform: scaleY(0.78); opacity: 0.7; }
  50% { transform: scaleY(1); opacity: 1; }
}
@keyframes live-blink {
  0%, 100% { opacity: 0.45; transform: scale(0.85); }
  50% { opacity: 1; transform: scale(1.15); }
}
@keyframes link-blink {
  0%, 100% { opacity: 0.35; }
  50% { opacity: 1; }
}
@keyframes spark-drift {
  0%, 100% { transform: translate3d(0, 0, 0) scale(0.8); opacity: 0.35; }
  50% { transform: translate3d(10px, -16px, 8px) scale(1.15); opacity: 1; }
}
</style>
