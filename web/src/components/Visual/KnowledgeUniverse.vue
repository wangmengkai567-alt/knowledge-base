<script setup lang="ts">
/** 知识宇宙：装饰性 3D 主体，不承载业务数据、不接收交互。 */
</script>

<template>
  <div class="universe-stage" aria-hidden="true">
    <div class="universe-aura" />
    <div class="universe-haze" />

    <svg class="universe-links" viewBox="0 0 520 340" fill="none" preserveAspectRatio="none">
      <defs>
        <linearGradient id="link-gradient" x1="260" y1="170" x2="500" y2="80" gradientUnits="userSpaceOnUse">
          <stop stop-color="#00c8ff" stop-opacity="0.9" />
          <stop offset="0.55" stop-color="#8b7dff" stop-opacity="0.5" />
          <stop offset="1" stop-color="#a855f7" stop-opacity="0.15" />
        </linearGradient>
        <filter id="link-glow" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="2.4" result="blur" />
          <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <path class="universe-link" d="M260 170 C210 135 160 118 104 126" />
      <path class="universe-link universe-link--b" d="M260 170 C318 120 376 94 438 104" />
      <path class="universe-link universe-link--c" d="M260 170 C212 220 170 250 112 262" />
      <path class="universe-link universe-link--d" d="M260 170 C320 214 372 252 436 246" />
      <path class="universe-link universe-link--e" d="M260 170 C258 112 278 70 306 42" />
      <path class="universe-link universe-link--f" d="M260 170 C234 232 246 286 268 314" />
      <circle class="universe-pulse" r="3" filter="url(#link-glow)">
        <animateMotion dur="5.2s" repeatCount="indefinite" path="M260 170 C210 135 160 118 104 126" />
      </circle>
      <circle class="universe-pulse universe-pulse--violet" r="2.6" filter="url(#link-glow)">
        <animateMotion dur="6.8s" repeatCount="indefinite" path="M260 170 C318 120 376 94 438 104" />
      </circle>
      <circle class="universe-pulse universe-pulse--cyan" r="2.8" filter="url(#link-glow)">
        <animateMotion dur="7.4s" repeatCount="indefinite" path="M260 170 C212 220 170 250 112 262" />
      </circle>
    </svg>

    <div class="universe-ring universe-ring--a" />
    <div class="universe-ring universe-ring--b" />
    <div class="universe-ring universe-ring--c" />
    <div class="universe-pedestal" />

    <div class="universe-core-layer">
      <div class="universe-core">
        <span class="universe-core__scan" />
        <span class="universe-core__glyph">AI</span>
        <span class="universe-core__label">KNOWLEDGE CORE</span>
        <span class="universe-core__dot" />
      </div>
    </div>

    <div class="universe-node-layer universe-node-layer--a">
      <div class="universe-node universe-node--violet">
        <span class="universe-node__icon">◇</span>
        <span class="universe-node__title">向量索引</span>
        <i /><i /><i />
      </div>
    </div>
    <div class="universe-node-layer universe-node-layer--b">
      <div class="universe-node universe-node--cyan">
        <span class="universe-node__icon">&lt;/&gt;</span>
        <span class="universe-node__title">代码文档</span>
        <i /><i />
      </div>
    </div>
    <div class="universe-node-layer universe-node-layer--c">
      <div class="universe-node universe-node--green">
        <span class="universe-node__icon">▦</span>
        <span class="universe-node__title">数据报表</span>
        <i /><i /><i />
      </div>
    </div>
    <div class="universe-node-layer universe-node-layer--d">
      <div class="universe-node universe-node--blue">
        <span class="universe-node__icon">▤</span>
        <span class="universe-node__title">产品手册</span>
        <i /><i />
      </div>
    </div>
    <div class="universe-node-layer universe-node-layer--e">
      <div class="universe-node universe-node--violet universe-node--small">
        <span class="universe-node__icon">⌘</span>
        <i /><i />
      </div>
    </div>

    <div class="universe-chart">
      <span /><span /><span /><span /><span /><span /><span /><span /><span />
    </div>
    <span class="universe-spark universe-spark--1" />
    <span class="universe-spark universe-spark--2" />
    <span class="universe-spark universe-spark--3" />
    <span class="universe-spark universe-spark--4" />
    <span class="universe-spark universe-spark--5" />
  </div>
</template>

<style scoped>
.universe-stage {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 260px;
  perspective: 1000px;
  transform-style: preserve-3d;
}
.universe-aura {
  position: absolute;
  left: 8%;
  right: 4%;
  top: 4%;
  bottom: 2%;
  border-radius: 50%;
  background:
    radial-gradient(ellipse at 50% 50%, rgba(90, 130, 255, 0.34), transparent 58%),
    radial-gradient(ellipse at 62% 68%, rgba(0, 200, 255, 0.2), transparent 62%);
  filter: blur(26px);
  animation: aura 8s ease-in-out infinite;
  translate: calc(var(--px, 0) * 4px) calc(var(--py, 0) * 4px);
}
.universe-haze {
  position: absolute;
  left: 18%;
  right: 10%;
  bottom: 4%;
  height: 30%;
  border-radius: 50%;
  background: linear-gradient(90deg, rgba(102, 85, 255, 0.2), rgba(0, 200, 255, 0.16), rgba(168, 85, 247, 0.12));
  filter: blur(30px);
  animation: haze 11s ease-in-out infinite;
}
.universe-links {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0.8;
  pointer-events: none;
}
.universe-link {
  stroke: url(#link-gradient);
  stroke-width: 1.2;
  stroke-dasharray: 3 9;
  filter: url(#link-glow);
  animation: link-flow 9s linear infinite;
}
.universe-link--b { animation-duration: 11s; }
.universe-link--c { animation-duration: 13s; animation-direction: reverse; }
.universe-link--d { animation-duration: 10s; }
.universe-link--e { animation-duration: 8s; }
.universe-link--f { animation-duration: 12s; animation-direction: reverse; }
.universe-pulse { fill: #8be9ff; }
.universe-pulse--violet { fill: #c4a2ff; }
.universe-pulse--cyan { fill: #7ce9ff; }
.universe-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  border-radius: 50%;
  border: 1px solid rgba(130, 200, 255, 0.3);
  box-shadow: 0 0 26px rgba(0, 200, 255, 0.12), inset 0 0 26px rgba(102, 85, 255, 0.12);
}
.universe-ring--a {
  width: 340px;
  height: 340px;
  margin: -170px 0 0 -170px;
  animation: ring-a 28s linear infinite;
}
.universe-ring--b {
  width: 265px;
  height: 265px;
  margin: -132px 0 0 -132px;
  border-color: rgba(168, 85, 247, 0.28);
  animation: ring-b 21s linear infinite reverse;
}
.universe-ring--c {
  width: 190px;
  height: 190px;
  margin: -95px 0 0 -95px;
  border-color: rgba(34, 211, 238, 0.24);
  animation: ring-c 17s linear infinite;
}
.universe-pedestal {
  position: absolute;
  left: 22%;
  right: 18%;
  bottom: 12%;
  height: 54px;
  border-radius: 50%;
  background: radial-gradient(ellipse, rgba(210, 245, 255, 0.8), rgba(0, 200, 255, 0.35) 26%, rgba(102, 85, 255, 0.24) 52%, transparent 74%);
  filter: blur(8px);
  animation: pedestal 6s ease-in-out infinite;
}

.universe-core-layer,
.universe-node-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  transform-style: preserve-3d;
}
.universe-core-layer {
  animation: core-drift 9s ease-in-out infinite;
  translate: calc(var(--px, 0) * -3px) calc(var(--py, 0) * -2px);
}
.universe-core {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 108px;
  height: 108px;
  margin: -54px 0 0 -54px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(190, 225, 255, 0.7);
  border-radius: 30px;
  background: linear-gradient(150deg, rgba(120, 100, 255, 0.5), rgba(15, 35, 90, 0.7));
  backdrop-filter: blur(18px) saturate(160%);
  box-shadow:
    0 24px 60px rgba(0, 8, 40, 0.45),
    0 0 50px rgba(102, 85, 255, 0.5),
    0 0 22px rgba(0, 200, 255, 0.3),
    inset 0 1px 0 rgba(255, 255, 255, 0.55);
  overflow: hidden;
}
.universe-core__scan {
  position: absolute;
  left: 0;
  right: 0;
  top: -40%;
  height: 44%;
  background: linear-gradient(180deg, transparent, rgba(0, 200, 255, 0.22), rgba(200, 240, 255, 0.5));
  animation: core-scan 4.6s ease-in-out infinite;
}
.universe-core__glyph {
  position: relative;
  font-size: 27px;
  font-weight: 800;
  letter-spacing: 0.04em;
  color: #f4f8ff;
  text-shadow: 0 0 18px rgba(0, 200, 255, 0.8);
}
.universe-core__label {
  position: relative;
  margin-top: 6px;
  font-size: 8px;
  letter-spacing: 0.12em;
  color: #9fe8ff;
}
.universe-core__dot {
  position: absolute;
  right: 10px;
  top: 10px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #6ee7b7;
  box-shadow: 0 0 10px 2px rgba(16, 185, 129, 0.7);
  animation: blink 2.4s ease-in-out infinite;
}

.universe-node {
  position: absolute;
  display: flex;
  flex-direction: column;
  gap: 5px;
  width: 74px;
  height: 86px;
  padding: 10px;
  border: 1px solid rgba(175, 215, 255, 0.5);
  border-radius: 14px;
  background: linear-gradient(145deg, rgba(150, 180, 255, 0.26), rgba(16, 38, 92, 0.62));
  backdrop-filter: blur(16px) saturate(150%);
  box-shadow: 0 18px 40px rgba(0, 8, 40, 0.38), 0 0 26px rgba(102, 85, 255, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.38);
  overflow: hidden;
}
.universe-node::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(115deg, transparent 20%, rgba(255, 255, 255, 0.2) 45%, transparent 66%);
  transform: translateX(-130%);
  animation: sheen 8s ease-in-out infinite;
}
.universe-node__icon { color: #b8d4ff; font-size: 15px; font-weight: 700; text-shadow: 0 0 12px rgba(0, 200, 255, 0.6); }
.universe-node__title { color: #dceaff; font-size: 9px; font-weight: 600; }
.universe-node i { display: block; height: 3px; border-radius: 99px; background: rgba(190, 215, 255, 0.42); }
.universe-node i:nth-of-type(2) { width: 80%; }
.universe-node i:nth-of-type(3) { width: 55%; }
.universe-node--violet { border-color: rgba(168, 85, 247, 0.55); background: linear-gradient(145deg, rgba(150, 90, 230, 0.4), rgba(30, 18, 76, 0.66)); }
.universe-node--cyan { border-color: rgba(0, 200, 255, 0.5); background: linear-gradient(145deg, rgba(20, 140, 200, 0.38), rgba(12, 40, 88, 0.66)); }
.universe-node--green { border-color: rgba(45, 212, 191, 0.45); background: linear-gradient(145deg, rgba(16, 140, 128, 0.34), rgba(12, 40, 76, 0.66)); }
.universe-node--small { width: 62px; height: 70px; }
.universe-node-layer--a { animation: node-a 11s ease-in-out infinite; translate: calc(var(--px, 0) * 9px) calc(var(--py, 0) * 5px); }
.universe-node-layer--b { animation: node-b 13s ease-in-out infinite; translate: calc(var(--px, 0) * 12px) calc(var(--py, 0) * -6px); }
.universe-node-layer--c { animation: node-c 10s ease-in-out infinite; translate: calc(var(--px, 0) * -8px) calc(var(--py, 0) * 9px); }
.universe-node-layer--d { animation: node-d 14s ease-in-out infinite; translate: calc(var(--px, 0) * 7px) calc(var(--py, 0) * 10px); }
.universe-node-layer--e { animation: node-e 9s ease-in-out infinite; translate: calc(var(--px, 0) * -11px) calc(var(--py, 0) * -5px); }
.universe-node-layer--a .universe-node { left: 9%; top: 24%; }
.universe-node-layer--b .universe-node { right: 7%; top: 17%; }
.universe-node-layer--c .universe-node { left: 14%; bottom: 9%; }
.universe-node-layer--d .universe-node { right: 10%; bottom: 14%; }
.universe-node-layer--e .universe-node { left: 47%; top: 3%; }

.universe-chart {
  position: absolute;
  left: 42%;
  right: 22%;
  bottom: 8%;
  height: 42px;
  display: flex;
  align-items: flex-end;
  gap: 5px;
  opacity: 0.85;
}
.universe-chart span {
  flex: 1;
  border-radius: 3px 3px 0 0;
  background: linear-gradient(180deg, rgba(0, 200, 255, 0.9), rgba(102, 85, 255, 0.12));
  animation: chart 3.4s ease-in-out infinite;
}
.universe-chart span:nth-child(1) { height: 34%; animation-delay: -0.2s; }
.universe-chart span:nth-child(2) { height: 62%; animation-delay: -0.6s; }
.universe-chart span:nth-child(3) { height: 42%; animation-delay: -1s; }
.universe-chart span:nth-child(4) { height: 84%; animation-delay: -1.4s; }
.universe-chart span:nth-child(5) { height: 56%; animation-delay: -1.8s; }
.universe-chart span:nth-child(6) { height: 72%; animation-delay: -2.2s; }
.universe-chart span:nth-child(7) { height: 38%; animation-delay: -2.6s; }
.universe-chart span:nth-child(8) { height: 66%; animation-delay: -3s; }
.universe-chart span:nth-child(9) { height: 48%; animation-delay: -3.3s; }

.universe-spark {
  position: absolute;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #8be9ff;
  box-shadow: 0 0 12px 3px rgba(0, 200, 255, 0.65);
}
.universe-spark--1 { left: 24%; top: 16%; animation: spark 7s ease-in-out infinite; }
.universe-spark--2 { right: 18%; top: 38%; animation: spark 9s ease-in-out -2s infinite; }
.universe-spark--3 { left: 30%; bottom: 22%; animation: spark 8s ease-in-out -4s infinite; }
.universe-spark--4 { right: 28%; bottom: 12%; animation: spark 10s ease-in-out -1s infinite; }
.universe-spark--5 { left: 52%; top: 8%; animation: spark 6.5s ease-in-out -3s infinite; }

@keyframes aura { 0%, 100% { opacity: 0.6; transform: scale(0.97); } 50% { opacity: 1; transform: scale(1.05); } }
@keyframes haze { 0%, 100% { opacity: 0.5; transform: translateX(-10px); } 50% { opacity: 0.85; transform: translateX(12px); } }
@keyframes pedestal { 0%, 100% { opacity: 0.6; transform: scaleX(0.94); } 50% { opacity: 1; transform: scaleX(1.05); } }
@keyframes ring-a { from { transform: rotateX(67deg) rotateZ(0deg); } to { transform: rotateX(67deg) rotateZ(360deg); } }
@keyframes ring-b { from { transform: rotateX(69deg) rotateZ(0deg); } to { transform: rotateX(69deg) rotateZ(-360deg); } }
@keyframes ring-c { from { transform: rotateX(64deg) rotateY(14deg) rotateZ(0deg); } to { transform: rotateX(64deg) rotateY(14deg) rotateZ(360deg); } }
@keyframes link-flow { to { stroke-dashoffset: -240; } }
@keyframes core-drift {
  0%, 100% { transform: translate3d(0, 0, 0) rotateY(-3deg); }
  50% { transform: translate3d(4px, -9px, 18px) rotateY(4deg); }
}
@keyframes core-scan { 0% { transform: translateY(0); opacity: 0; } 20% { opacity: 0.9; } 85% { opacity: 0.7; } 100% { transform: translateY(340%); opacity: 0; } }
@keyframes blink { 0%, 100% { opacity: 0.45; transform: scale(0.85); } 50% { opacity: 1; transform: scale(1.15); } }
@keyframes sheen { 0%, 55% { transform: translateX(-130%); } 85%, 100% { transform: translateX(130%); } }
@keyframes node-a {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(-2deg) translateZ(-8px); }
  50% { transform: translate3d(10px, -12px, 12px) rotateZ(2deg) translateZ(8px); }
}
@keyframes node-b {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(2deg) translateZ(2px); }
  55% { transform: translate3d(-12px, 10px, 16px) rotateZ(-3deg) translateZ(18px); }
}
@keyframes node-c {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(-1deg) translateZ(4px); }
  45% { transform: translate3d(12px, -9px, 14px) rotateZ(3deg) translateZ(16px); }
}
@keyframes node-d {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(2deg) translateZ(-10px); }
  60% { transform: translate3d(-9px, -11px, 8px) rotateZ(-2deg) translateZ(4px); }
}
@keyframes node-e {
  0%, 100% { transform: translate3d(0, 0, 0) rotateZ(1deg) translateZ(-6px); }
  50% { transform: translate3d(8px, 14px, 10px) rotateZ(-4deg) translateZ(6px); }
}
@keyframes chart { 0%, 100% { transform: scaleY(0.76); opacity: 0.65; } 50% { transform: scaleY(1); opacity: 1; } }
@keyframes spark { 0%, 100% { transform: translate3d(0, 0, 0) scale(0.8); opacity: 0.35; } 50% { transform: translate3d(10px, -15px, 8px) scale(1.2); opacity: 1; } }
</style>
