<script setup lang="ts">
/**
 * 首页 Hero 右侧视觉主体：透明玻璃知识立方体（内嵌文档页堆叠）+ 网络球体 + 轨道 + 发光基座 + 环绕卡片。
 * 纯 CSS 3D / SVG 动态生成，不使用静态图片，不承载业务数据。
 */
import { computed } from 'vue'

interface SphereNode {
  x: number
  y: number
  z: number
  r: number
  o: number
}
interface SphereLink {
  x1: number
  y1: number
  x2: number
  y2: number
  o: number
}

/** Fibonacci 球面采样 → 网络球体的节点与近邻连线。 */
const sphere = computed(() => {
  const R = 152
  const cx = 280
  const cy = 150
  const count = 48
  const raw: { x: number; y: number; z: number }[] = []
  for (let i = 0; i < count; i++) {
    const y = 1 - (i / (count - 1)) * 2
    const r = Math.sqrt(Math.max(0, 1 - y * y))
    const theta = i * Math.PI * (3 - Math.sqrt(5))
    raw.push({ x: Math.cos(theta) * r, y, z: Math.sin(theta) * r })
  }
  const tilt = -0.16
  const nodes: SphereNode[] = raw.map((p) => {
    const yy = p.y * Math.cos(tilt) - p.z * Math.sin(tilt)
    const zz = p.y * Math.sin(tilt) + p.z * Math.cos(tilt)
    const depth = (zz + 1) / 2
    return {
      x: cx + p.x * R,
      y: cy + yy * R * 0.95,
      z: zz,
      r: 1.4 + depth * 1.8,
      o: 0.24 + depth * 0.72,
    }
  })
  const links: SphereLink[] = []
  for (let i = 0; i < count; i++) {
    const near = raw
      .map((p, j) => ({
        j,
        d: (p.x - raw[i].x) ** 2 + (p.y - raw[i].y) ** 2 + (p.z - raw[i].z) ** 2,
      }))
      .filter((o) => o.j !== i)
      .sort((a, b) => a.d - b.d)
      .slice(0, 2)
    for (const o of near) {
      if (o.j <= i) continue
      const a = nodes[i]
      const b = nodes[o.j]
      links.push({
        x1: a.x, y1: a.y, x2: b.x, y2: b.y,
        o: 0.1 + ((a.z + b.z) / 2 + 1) * 0.16,
      })
    }
  }
  return { nodes, links }
})

/** 经纬线：球体骨架。 */
const globe = computed(() => {
  const R = 152
  const cx = 280
  const cy = 150
  const lats: { cy: number; rx: number; ry: number }[] = []
  for (let deg = -60; deg <= 60; deg += 30) {
    const phi = (deg * Math.PI) / 180
    const rx = Math.cos(phi) * R
    lats.push({ cy: cy + Math.sin(phi) * R * 0.95, rx, ry: rx * 0.24 })
  }
  const longs: { rx: number; ry: number }[] = []
  for (let deg = 0; deg < 180; deg += 30) {
    longs.push({ rx: Math.abs(Math.cos((deg * Math.PI) / 180)) * R, ry: R * 0.95 })
  }
  return { cx, cy, lats, longs }
})

const ellipsePath = (cx: number, cy: number, rx: number, ry: number) =>
  `M${cx - rx} ${cy} a${rx} ${ry} 0 1 0 ${rx * 2} 0 a${rx} ${ry} 0 1 0 ${-rx * 2} 0`
</script>

<template>
  <div class="knowledge-core" aria-hidden="true">
    <div class="knowledge-core__aura" />
    <div class="knowledge-core__wave" />

    <!-- 网络球体（球面骨架 + 节点连线） -->
    <svg class="core-globe" viewBox="0 0 560 320" preserveAspectRatio="none">
      <defs>
        <filter id="globe-glow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="1.8" result="blur" />
          <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
        <radialGradient id="globe-fill" cx="50%" cy="46%" r="52%">
          <stop stop-color="#1e5bff" stop-opacity="0.22" />
          <stop offset="0.62" stop-color="#5b2dff" stop-opacity="0.12" />
          <stop offset="1" stop-color="#0a1a5e" stop-opacity="0" />
        </radialGradient>
      </defs>
      <circle :cx="globe.cx" :cy="globe.cy" r="152" fill="url(#globe-fill)" />
      <circle class="globe-outline" :cx="globe.cx" :cy="globe.cy" r="152" />
      <g class="globe-grid">
        <ellipse
          v-for="(l, i) in globe.lats"
          :key="`lat-${i}`"
          :cx="globe.cx" :cy="l.cy" :rx="l.rx" :ry="l.ry"
        />
        <ellipse
          v-for="(l, i) in globe.longs"
          :key="`long-${i}`"
          :cx="globe.cx" :cy="globe.cy" :rx="l.rx" :ry="l.ry"
        />
      </g>
      <g class="globe-links">
        <line
          v-for="(k, i) in sphere.links"
          :key="`gl-${i}`"
          :x1="k.x1" :y1="k.y1" :x2="k.x2" :y2="k.y2"
          :stroke-opacity="k.o"
        />
      </g>
      <g class="globe-nodes" filter="url(#globe-glow)">
        <circle
          v-for="(n, i) in sphere.nodes"
          :key="`gn-${i}`"
          class="globe-node"
          :cx="n.x" :cy="n.y" :r="n.r"
          fill="#cdf3ff"
          :fill-opacity="n.o"
          :style="{ animationDelay: `${(i * 0.23).toFixed(2)}s` }"
        />
      </g>
    </svg>

    <!-- 轨道环 -->
    <svg class="core-orbits" viewBox="0 0 560 320" preserveAspectRatio="none">
      <defs>
        <linearGradient id="orbit-gradient" x1="0" y1="0" x2="560" y2="320" gradientUnits="userSpaceOnUse">
          <stop stop-color="#6655ff" stop-opacity="0.05" />
          <stop offset="0.24" stop-color="#00c8ff" stop-opacity="0.95" />
          <stop offset="0.52" stop-color="#d8f7ff" stop-opacity="0.9" />
          <stop offset="0.8" stop-color="#a855f7" stop-opacity="0.6" />
          <stop offset="1" stop-color="#00c8ff" stop-opacity="0.04" />
        </linearGradient>
        <linearGradient id="orbit-gradient-b" x1="560" y1="0" x2="0" y2="320" gradientUnits="userSpaceOnUse">
          <stop stop-color="#a855f7" stop-opacity="0.05" />
          <stop offset="0.38" stop-color="#22d3ee" stop-opacity="0.9" />
          <stop offset="0.74" stop-color="#6655ff" stop-opacity="0.65" />
          <stop offset="1" stop-color="#00c8ff" stop-opacity="0.04" />
        </linearGradient>
        <filter id="orbit-glow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="3" result="blur" />
          <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <g transform="rotate(-11 280 228)">
        <ellipse class="orbit-ring orbit-ring--outer" cx="280" cy="228" rx="222" ry="66" />
        <ellipse class="orbit-ring orbit-ring--mid" cx="280" cy="228" rx="172" ry="48" />
        <circle class="orbit-dot" r="4" fill="#e6fdff" filter="url(#orbit-glow)">
          <animateMotion dur="11s" repeatCount="indefinite" :path="ellipsePath(280, 228, 222, 66)" />
        </circle>
        <circle class="orbit-dot" r="3" fill="#c4a2ff" filter="url(#orbit-glow)">
          <animateMotion dur="16s" begin="-6s" repeatCount="indefinite" :path="ellipsePath(280, 228, 222, 66)" />
        </circle>
        <circle class="orbit-dot" r="2.8" fill="#7ce9ff" filter="url(#orbit-glow)">
          <animateMotion dur="13s" begin="-3s" repeatCount="indefinite" :path="ellipsePath(280, 228, 172, 48)" />
        </circle>
      </g>
    </svg>

    <!-- 发光基座 -->
    <div class="core-pedestal">
      <span class="pedestal-glow" />
      <span class="pedestal-ring pedestal-ring--far" />
      <span class="pedestal-drum" />
      <span class="pedestal-top" />
      <span class="pedestal-ring pedestal-ring--near" />
      <span class="pedestal-column" />
    </div>

    <!-- 中央透明知识立方体 -->
    <div class="core-cube">
      <span class="cube-face cube-face--back" />
      <span class="cube-face cube-face--left" />
      <span class="cube-face cube-face--right" />
      <span class="cube-face cube-face--top" />
      <span class="cube-face cube-face--bottom" />

      <!-- 内部文档页堆叠 -->
      <div class="cube-stack">
        <span class="cube-sheet cube-sheet--4" />
        <span class="cube-sheet cube-sheet--3" />
        <span class="cube-sheet cube-sheet--2" />
        <span class="cube-sheet cube-sheet--1">
          <svg class="sheet-glyph" viewBox="0 0 60 40" fill="none">
            <g stroke="#e8fbff" stroke-width="1.1" stroke-opacity="0.9">
              <path d="M30 6 44 14v14L30 36 16 28V14Z" />
              <path d="M30 6v30M16 14l14 8 14-8M16 28l14-6 14 6" stroke-opacity="0.55" />
            </g>
            <g fill="#ffffff">
              <circle cx="30" cy="6" r="2.6" />
              <circle cx="44" cy="14" r="2.2" />
              <circle cx="16" cy="14" r="2.2" />
              <circle cx="44" cy="28" r="2.2" />
              <circle cx="16" cy="28" r="2.2" />
              <circle cx="30" cy="36" r="2.6" />
              <circle cx="30" cy="22" r="2.4" />
            </g>
          </svg>
          <p class="sheet-title">AI 知识库</p>
          <div class="sheet-lines"><i /><i /><i /></div>
        </span>
      </div>

      <span class="cube-face cube-face--front" />
    </div>

    <!-- 环绕功能卡片：左内侧倾、右内侧倾，统一朝中心汇聚 -->
    <div class="core-panel core-panel--docs">
      <p class="core-panel__title"><span>▧</span> 文档知识</p>
      <div class="file-chips"><b>W</b><b>PDF</b><b>X</b><b>P</b><em>...</em></div>
    </div>
    <div class="core-panel core-panel--code">
      <p class="core-panel__title"><span>&lt;/&gt;</span> 代码知识</p>
      <div class="code-lines"><i /><i /><i /><i /></div>
    </div>
    <div class="core-panel core-panel--data">
      <p class="core-panel__title"><span>▦</span> 结构化数据</p>
      <div class="mini-bars"><i /><i /><i /><i /><i /><i /><i /></div>
    </div>
    <div class="core-panel core-panel--search">
      <p class="core-panel__title"><span>⌕</span> 智能检索</p>
      <div class="core-panel__line" />
      <div class="core-panel__line core-panel__line--short" />
    </div>
    <div class="core-panel core-panel--rag">
      <p class="core-panel__title"><span>◇</span> RAG 增强</p>
      <div class="rag-flow"><i>文档</i><b>→</b><i>向量</i><b>→</b><i>图谱</i></div>
    </div>
    <div class="core-panel core-panel--graph">
      <p class="core-panel__title"><span>◈</span> 知识图谱</p>
      <svg viewBox="0 0 100 34" fill="none">
        <g stroke="#7ce9ff" stroke-opacity="0.7" stroke-width="1">
          <path d="M14 26 34 9 56 22 82 7M34 9l22 13 26-15M14 26l42-4" />
        </g>
        <circle cx="14" cy="26" r="2.8" fill="#7ce9ff" />
        <circle cx="34" cy="9" r="2.8" fill="#b9a6ff" />
        <circle cx="56" cy="22" r="3.2" fill="#00c8ff" />
        <circle cx="82" cy="7" r="2.8" fill="#7ce9ff" />
      </svg>
    </div>
    <div class="core-panel core-panel--analytics">
      <p class="core-panel__title"><span>◔</span> 知识分析</p>
      <div class="analytics-row"><span class="analytics-donut" /><span class="analytics-bars"><i /><i /><i /><i /></span></div>
    </div>
  </div>
</template>

<style scoped>
.knowledge-core {
  position: relative;
  width: 560px;
  height: 320px;
  perspective: 820px;
  perspective-origin: 50% 48%;
}
.knowledge-core__aura {
  position: absolute;
  inset: 2% 0;
  border-radius: 50%;
  background:
    radial-gradient(ellipse at 50% 40%, rgba(0, 200, 255, 0.24), transparent 52%),
    radial-gradient(ellipse at 68% 68%, rgba(168, 85, 247, 0.28), transparent 64%),
    radial-gradient(ellipse at 38% 70%, rgba(102, 85, 255, 0.2), transparent 58%);
  filter: blur(26px);
  animation: core-aura 8s ease-in-out infinite;
}
.knowledge-core__wave {
  position: absolute;
  left: 6%;
  right: -10%;
  bottom: -16%;
  height: 54%;
  background-image:
    radial-gradient(circle, rgba(0, 200, 255, 0.85) 1px, transparent 1.6px),
    radial-gradient(circle, rgba(168, 85, 247, 0.45) 1px, transparent 1.8px);
  background-size: 12px 10px, 24px 20px;
  background-position: 0 0, 7px 5px;
  mask-image: radial-gradient(ellipse at 52% 48%, #000 6%, transparent 74%);
  transform: perspective(420px) rotateX(67deg);
  transform-origin: bottom;
  opacity: 0.9;
  filter: drop-shadow(0 0 5px rgba(0, 200, 255, 0.38));
  animation: wave-drift 8s linear infinite;
}

/* ---------- 网络球体 ---------- */
.core-globe {
  position: absolute;
  inset: 0;
  z-index: 2;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
}
.globe-grid ellipse {
  fill: none;
  stroke: rgba(130, 205, 255, 0.3);
  stroke-width: 0.75;
  stroke-dasharray: 3 5;
}
.globe-outline {
  fill: none;
  stroke: rgba(150, 220, 255, 0.34);
  stroke-width: 1;
  stroke-dasharray: 2 6;
}
.globe-links line { stroke: #9fe0ff; stroke-width: 0.65; }
.globe-node { animation: node-twinkle 5.5s ease-in-out infinite; }
.globe-nodes { animation: globe-drift 18s ease-in-out infinite; transform-origin: 280px 146px; }

/* ---------- 轨道 ---------- */
.core-orbits {
  position: absolute;
  inset: 0;
  z-index: 7;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
}
.orbit-ring { fill: none; stroke-linecap: round; }
.orbit-ring--outer {
  stroke: url(#orbit-gradient);
  stroke-width: 2.6;
  stroke-dasharray: 130 24 300 30;
  filter: url(#orbit-glow);
  animation: orbit-flow 14s linear infinite;
}
.orbit-ring--mid {
  stroke: url(#orbit-gradient-b);
  stroke-width: 1.5;
  stroke-dasharray: 80 22 210 26;
  animation: orbit-flow 18s linear infinite reverse;
}
.orbit-dot { opacity: 0.95; }

/* ---------- 基座 ---------- */
.core-pedestal {
  position: absolute;
  left: 50%;
  bottom: -3%;
  z-index: 4;
  width: 340px;
  height: 108px;
  margin-left: -170px;
  pointer-events: none;
}
.pedestal-glow {
  position: absolute;
  left: 50%;
  top: 4px;
  width: 316px;
  height: 120px;
  margin-left: -158px;
  border-radius: 50%;
  background: radial-gradient(ellipse at 50% 42%, rgba(160, 242, 255, 0.44), rgba(0, 180, 255, 0.24) 44%, rgba(150, 90, 255, 0.16) 64%, transparent 80%);
  filter: blur(18px);
  animation: pedestal-pulse 6s ease-in-out infinite;
}
.pedestal-ring {
  position: absolute;
  left: 50%;
  border-radius: 50%;
  border: 1.4px solid rgba(0, 220, 255, 0.5);
  transform: translateX(-50%);
  box-shadow: 0 0 16px rgba(0, 200, 255, 0.4);
}
.pedestal-ring--far { bottom: 0; width: 312px; height: 68px; border-color: rgba(120, 150, 255, 0.34); }
.pedestal-ring--near { bottom: 16px; width: 254px; height: 54px; border-color: rgba(0, 220, 255, 0.62); animation: ring-breathe 5s ease-in-out infinite; }
.pedestal-drum {
  position: absolute;
  left: 50%;
  top: 44px;
  width: 228px;
  height: 40px;
  margin-left: -114px;
  border-radius: 114px / 15px;
  background: linear-gradient(180deg, rgba(150, 240, 255, 0.66), rgba(40, 100, 210, 0.6) 42%, rgba(18, 32, 96, 0.5));
  box-shadow:
    inset 0 2px 12px rgba(215, 252, 255, 0.6),
    inset 0 -6px 14px rgba(0, 40, 120, 0.5),
    0 0 26px rgba(0, 200, 255, 0.42);
}
.pedestal-top {
  position: absolute;
  left: 50%;
  top: 29px;
  width: 228px;
  height: 32px;
  margin-left: -114px;
  border-radius: 50%;
  border: 1.6px solid rgba(205, 253, 255, 0.95);
  background: radial-gradient(ellipse at 50% 50%, rgba(214, 250, 255, 0.62), rgba(70, 160, 250, 0.5) 46%, rgba(34, 82, 200, 0.58) 76%, rgba(22, 44, 130, 0.5));
  box-shadow: 0 0 24px rgba(130, 238, 255, 0.6), inset 0 0 22px rgba(190, 245, 255, 0.5);
  animation: top-breathe 5s ease-in-out infinite;
}
.pedestal-column {
  position: absolute;
  left: 50%;
  bottom: 40px;
  width: 118px;
  height: 96px;
  margin-left: -59px;
  background: linear-gradient(180deg, transparent, rgba(140, 235, 255, 0.4) 55%, rgba(190, 250, 255, 0.75));
  filter: blur(9px);
  mask-image: linear-gradient(180deg, transparent, #000 40%, #000 100%);
  animation: column-fade 4.5s ease-in-out infinite;
}

/* ---------- 中央立方体 ---------- */
.core-cube {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 6;
  width: 138px;
  height: 138px;
  margin: -81px 0 0 -69px;
  transform-style: preserve-3d;
  transform: rotateX(-13deg) rotateY(-24deg) rotateZ(-2deg);
  animation: cube-float 10s ease-in-out infinite;
  pointer-events: none;
}
.cube-face {
  position: absolute;
  inset: 0;
  border-radius: 11px;
  border: 1.5px solid rgba(190, 246, 255, 0.85);
  background: linear-gradient(150deg, rgba(120, 225, 255, 0.22), rgba(60, 130, 255, 0.09) 48%, rgba(140, 90, 255, 0.18));
  box-shadow:
    inset 0 0 26px rgba(120, 225, 255, 0.3),
    0 0 18px rgba(0, 200, 255, 0.28);
}
.cube-face--front { transform: translateZ(69px); }
.cube-face--back { transform: translateZ(-69px) rotateY(180deg); }
.cube-face--right { transform: rotateY(90deg) translateZ(69px); }
.cube-face--left { transform: rotateY(-90deg) translateZ(69px); }
.cube-face--top { transform: rotateX(90deg) translateZ(69px); }
.cube-face--bottom { transform: rotateX(-90deg) translateZ(69px); }

/* 内部文档页堆叠 */
.cube-stack {
  position: absolute;
  inset: 0;
  transform-style: preserve-3d;
}
.cube-sheet {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 100px;
  height: 122px;
  margin: -62px 0 0 -50px;
  border-radius: 11px;
  border: 1px solid rgba(200, 245, 255, 0.6);
  background: linear-gradient(158deg, rgba(170, 235, 255, 0.34), rgba(96, 160, 255, 0.2) 55%, rgba(150, 120, 255, 0.24));
  box-shadow: inset 0 0 20px rgba(150, 230, 255, 0.32);
}
.cube-sheet--4 { transform: translate3d(13px, -13px, 16px) rotateZ(-3deg); }
.cube-sheet--3 { transform: translate3d(9px, -9px, 28px) rotateZ(-3deg); }
.cube-sheet--2 { transform: translate3d(4px, -4px, 40px) rotateZ(-3deg); }
.cube-sheet--1 {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 15px;
  transform: translate3d(0, 0, 52px) rotateZ(-3deg);
  border-color: rgba(220, 250, 255, 0.8);
  background: linear-gradient(158deg, rgba(74, 168, 255, 0.92), rgba(96, 104, 250, 0.86) 52%, rgba(124, 88, 246, 0.88));
  box-shadow:
    inset 0 0 24px rgba(180, 235, 255, 0.38),
    0 0 20px rgba(90, 170, 255, 0.4);
  box-sizing: border-box;
}
.sheet-glyph { width: 52px; height: 36px; }
.sheet-title {
  margin: 5px 0 7px;
  color: #f6fdff;
  font: 750 13px/1.1 Inter, "PingFang SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.05em;
  text-shadow: 0 0 16px rgba(180, 240, 255, 0.9), 0 1px 8px rgba(0, 20, 80, 0.6);
}
.sheet-lines { display: flex; flex-direction: column; gap: 4px; width: 72%; }
.sheet-lines i { height: 3px; border-radius: 99px; background: linear-gradient(90deg, rgba(255, 255, 255, 0.9), rgba(210, 240, 255, 0.5)); }
.sheet-lines i:nth-child(1) { width: 100%; }
.sheet-lines i:nth-child(2) { width: 78%; }
.sheet-lines i:nth-child(3) { width: 88%; }

/* ---------- 环绕卡片 ---------- */
.core-panel {
  --ry: 24deg;
  --rz: 7deg;
  --rim: 90deg;
  --dx: 6px;
  --dy: -5px;
  position: absolute;
  z-index: 8;
  width: 116px;
  padding: 8px 10px;
  border: 1px solid rgba(150, 205, 255, 0.42);
  border-radius: 13px;
  background: linear-gradient(145deg, rgba(38, 82, 168, 0.62), rgba(12, 26, 76, 0.74));
  backdrop-filter: blur(14px) saturate(150%);
  box-shadow:
    0 16px 34px rgba(0, 8, 40, 0.42),
    0 0 22px rgba(102, 85, 255, 0.22),
    inset 0 1px 0 rgba(255, 255, 255, 0.34);
  overflow: hidden;
  pointer-events: none;
  transform: rotateX(6deg) rotateY(var(--ry)) rotateZ(var(--rz));
  animation: panel-float 11s ease-in-out infinite;
}
/* 朝向核心一侧的边缘高光，强化“朝中心倾斜”的读感 */
.core-panel::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(var(--rim), transparent 44%, rgba(0, 220, 255, 0.3));
  pointer-events: none;
}
.core-panel::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(115deg, transparent 20%, rgba(255, 255, 255, 0.2) 46%, transparent 65%);
  transform: translateX(-130%);
  animation: panel-sheen 9s ease-in-out infinite;
}
.core-panel__title {
  position: relative;
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 0 0 6px;
  color: #e6f4ff;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}
.core-panel__title span { color: #8be9ff; font-size: 11px; text-shadow: 0 0 10px rgba(0, 200, 255, 0.75); }
.core-panel__line { position: relative; height: 4px; border-radius: 99px; background: rgba(170, 210, 255, 0.42); margin-top: 5px; }
.core-panel__line--short { width: 62%; }

/* 左侧：正面朝右（朝中心）倾斜 */
.core-panel--docs { left: 0; top: 4%; --ry: 25deg; --rz: 8deg; --rim: 90deg; --dx: 7px; --dy: -5px; animation-duration: 10s; }
.core-panel--code { left: 2%; top: 33%; --ry: 22deg; --rz: 6deg; --rim: 90deg; --dx: -5px; --dy: 6px; animation-duration: 12.5s; animation-delay: -1.6s; }
.core-panel--data { left: 5%; top: 64%; --ry: 26deg; --rz: 9deg; --rim: 90deg; --dx: 6px; --dy: 5px; animation-duration: 11.5s; animation-delay: -3.2s; }

/* 右侧：正面朝左（朝中心）倾斜 */
.core-panel--search { right: 0; top: 2%; --ry: -25deg; --rz: -8deg; --rim: 270deg; --dx: -7px; --dy: -5px; animation-duration: 13s; animation-delay: -0.8s; }
.core-panel--rag { right: 1%; top: 26%; --ry: -22deg; --rz: -6deg; --rim: 270deg; --dx: 5px; --dy: 6px; animation-duration: 10.5s; animation-delay: -2.4s; }
.core-panel--graph { right: 2%; top: 50%; --ry: -26deg; --rz: -9deg; --rim: 270deg; --dx: -6px; --dy: -5px; animation-duration: 14s; animation-delay: -4s; }
.core-panel--analytics { right: 0; top: 74%; --ry: -23deg; --rz: -7deg; --rim: 270deg; --dx: 6px; --dy: 5px; animation-duration: 12s; animation-delay: -5.5s; }

.file-chips { position: relative; display: flex; align-items: center; gap: 4px; }
.file-chips b {
  display: grid;
  place-items: center;
  min-width: 17px;
  height: 17px;
  padding: 0 3px;
  border-radius: 5px;
  background: rgba(120, 170, 255, 0.26);
  color: #d9efff;
  font-size: 7.5px;
}
.file-chips em { color: #9fc4ff; font-size: 9px; font-style: normal; }
.code-lines { position: relative; display: flex; flex-direction: column; gap: 4px; }
.code-lines i { height: 3px; border-radius: 99px; background: linear-gradient(90deg, rgba(0, 200, 255, 0.6), rgba(168, 85, 247, 0.26)); }
.code-lines i:nth-child(2) { width: 78%; }
.code-lines i:nth-child(3) { width: 55%; }
.code-lines i:nth-child(4) { width: 88%; }
.mini-bars { position: relative; display: flex; align-items: flex-end; gap: 3px; height: 26px; }
.mini-bars i { flex: 1; border-radius: 2px 2px 0 0; background: linear-gradient(180deg, rgba(0, 200, 255, 0.85), rgba(102, 85, 255, 0.12)); animation: bar-wave 3.4s ease-in-out infinite; }
.mini-bars i:nth-child(1) { height: 40%; }
.mini-bars i:nth-child(2) { height: 68%; animation-delay: -0.4s; }
.mini-bars i:nth-child(3) { height: 46%; animation-delay: -0.8s; }
.mini-bars i:nth-child(4) { height: 84%; animation-delay: -1.2s; }
.mini-bars i:nth-child(5) { height: 58%; animation-delay: -1.6s; }
.mini-bars i:nth-child(6) { height: 74%; animation-delay: -2s; }
.mini-bars i:nth-child(7) { height: 38%; animation-delay: -2.4s; }
.rag-flow { position: relative; display: flex; align-items: center; gap: 3px; }
.rag-flow i { padding: 3px 4px; border-radius: 5px; background: rgba(102, 85, 255, 0.2); color: #c9d9ff; font-size: 7.5px; font-style: normal; white-space: nowrap; }
.rag-flow b { color: #7ce9ff; font-size: 8px; }
.core-panel--graph svg { position: relative; width: 100%; height: 28px; }
.analytics-row { position: relative; display: flex; align-items: center; gap: 7px; }
.analytics-donut {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  border-radius: 50%;
  background: conic-gradient(#00c8ff 0 55%, rgba(168, 85, 247, 0.5) 55% 78%, rgba(120, 160, 255, 0.18) 78% 100%);
  -webkit-mask: radial-gradient(circle, transparent 46%, #000 48%);
  mask: radial-gradient(circle, transparent 46%, #000 48%);
  filter: drop-shadow(0 0 6px rgba(0, 200, 255, 0.55));
  animation: donut-spin 9s linear infinite;
}
.analytics-bars { display: flex; align-items: flex-end; flex: 1; gap: 3px; height: 22px; }
.analytics-bars i { flex: 1; border-radius: 2px 2px 0 0; background: linear-gradient(180deg, rgba(0, 200, 255, 0.8), rgba(102, 85, 255, 0.15)); animation: bar-wave 3s ease-in-out infinite; }
.analytics-bars i:nth-child(1) { height: 42%; }
.analytics-bars i:nth-child(2) { height: 72%; animation-delay: -0.6s; }
.analytics-bars i:nth-child(3) { height: 52%; animation-delay: -1.2s; }
.analytics-bars i:nth-child(4) { height: 86%; animation-delay: -1.8s; }

/* ---------- 动画 ---------- */
@keyframes core-aura { 0%, 100% { opacity: 0.65; transform: scale(0.97); } 50% { opacity: 1; transform: scale(1.05); } }
@keyframes wave-drift { from { background-position: 0 0, 7px 5px; } to { background-position: 12px 10px, 31px 25px; } }
@keyframes orbit-flow { to { stroke-dashoffset: -420; } }
@keyframes node-twinkle { 0%, 100% { opacity: 0.45; } 50% { opacity: 1; } }
@keyframes globe-drift { 0%, 100% { transform: rotate(-1.2deg) translateY(0); } 50% { transform: rotate(1.2deg) translateY(-4px); } }
@keyframes pedestal-pulse { 0%, 100% { opacity: 0.6; transform: scale(0.94); } 50% { opacity: 1; transform: scale(1.06); } }
@keyframes ring-breathe { 0%, 100% { opacity: 0.5; } 50% { opacity: 1; } }
@keyframes top-breathe { 0%, 100% { opacity: 0.84; } 50% { opacity: 1; } }
@keyframes column-fade { 0%, 100% { opacity: 0.4; } 50% { opacity: 0.85; } }
@keyframes cube-float {
  0%, 100% { transform: rotateX(-13deg) rotateY(-24deg) rotateZ(-2deg) translateY(0); }
  50% { transform: rotateX(-10deg) rotateY(-19deg) rotateZ(-1deg) translateY(-8px); }
}
@keyframes panel-float {
  0%, 100% { transform: rotateX(6deg) rotateY(var(--ry)) rotateZ(var(--rz)) translate3d(0, 0, 0); }
  50% { transform: rotateX(4deg) rotateY(calc(var(--ry) * 0.82)) rotateZ(var(--rz)) translate3d(var(--dx), var(--dy), 0); }
}
@keyframes panel-sheen { 0%, 60% { transform: translateX(-130%); } 90%, 100% { transform: translateX(130%); } }
@keyframes bar-wave { 0%, 100% { transform: scaleY(0.76); opacity: 0.7; } 50% { transform: scaleY(1); opacity: 1; } }
@keyframes donut-spin { to { transform: rotate(360deg); } }
</style>
