<script setup lang="ts">
/**
 * 全站统一动态背景：粒子 + 连线 + 鼠标扰动 + 流动光带 + 底部数字网格波浪。
 * 使用单个 canvas，固定视口，pointer-events: none，不阻塞任何业务交互。
 * 支持 prefers-reduced-motion 与低性能设备降级。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

const canvasRef = ref<HTMLCanvasElement | null>(null)
let frame = 0
let media: MediaQueryList | null = null
let onMotionChange: (() => void) | null = null

interface Particle {
  x: number
  y: number
  vx: number
  vy: number
  r: number
  base: number
  phase: number
  depth: number
}

function init() {
  const canvas = canvasRef.value
  if (!canvas) return () => {}
  const ctx = canvas.getContext('2d', { alpha: true })
  if (!ctx) return () => {}

  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const lowEnd = (navigator.hardwareConcurrency || 4) <= 2 ||
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory !== undefined &&
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory! <= 2
  if (reduce || lowEnd) {
    document.documentElement.classList.add('low-motion')
    return () => document.documentElement.classList.remove('low-motion')
  }

  let width = 0
  let height = 0
  let dpr = 1
  let particles: Particle[] = []
  const pointer = { x: -999, y: -999, active: false }
  let last = performance.now()
  let elapsed = 0

  const palette = [
    [102, 85, 255],
    [0, 200, 255],
    [168, 85, 247],
    [34, 211, 238],
  ] as const

  function resize() {
    const c = canvasRef.value
    if (!c) return
    width = window.innerWidth
    height = window.innerHeight
    dpr = Math.min(window.devicePixelRatio || 1, 1.75)
    c.width = Math.floor(width * dpr)
    c.height = Math.floor(height * dpr)
    c.style.width = `${width}px`
    c.style.height = `${height}px`
    ctx!.setTransform(dpr, 0, 0, dpr, 0, 0)
    const count = Math.min(64, Math.max(28, Math.floor((width * height) / 26000)))
    particles = Array.from({ length: count }, () => {
      const depth = 0.35 + Math.random() * 0.65
      const angle = Math.random() * Math.PI * 2
      const speed = (0.06 + Math.random() * 0.18) * depth
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 0.03,
        r: (0.6 + Math.random() * 1.5) * depth,
        base: 0.2 + Math.random() * 0.45,
        phase: Math.random() * Math.PI * 2,
        depth,
      }
    })
  }

  function onPointer(e: PointerEvent) {
    pointer.x = e.clientX
    pointer.y = e.clientY
    pointer.active = true
  }
  function onPointerLeave() {
    pointer.active = false
  }

  function drawGrid(t: number) {
    // 底部起伏的数字波面：密集发光点 + 柔和波峰，始终位于内容之下。
    const horizon = height * 0.68
    const rows = 20
    const cols = Math.max(32, Math.min(76, Math.floor(width / 20)))
    ctx!.save()
    for (let r = 0; r < rows; r++) {
      const p = r / (rows - 1)
      const wave = Math.sin(t * 0.00055 + p * 3.6) * (16 + p * 54) +
        Math.sin(t * 0.00032 + p * 7.1) * (6 + p * 18)
      const y = horizon + p * p * (height - horizon) * 1.28 + wave * (0.35 + p)
      for (let c = 0; c <= cols; c++) {
        const q = c / cols
        const x = q * width + Math.sin(t * 0.0004 + c * 0.32) * (3 + p * 12)
        const crest = (Math.sin(q * Math.PI * 2.2 + t * 0.0004 + p * 2.4) + 1) / 2
        const alpha = (0.1 + p * 0.34 + crest * 0.22) * (0.65 + p * 0.35)
        const cr = Math.floor(90 + crest * 60)
        const cg = Math.floor(150 + crest * 70)
        ctx!.fillStyle = `rgba(${cr}, ${cg}, 255, ${alpha.toFixed(3)})`
        const radius = 0.6 + p * 1.05 + crest * 0.45
        ctx!.beginPath()
        ctx!.arc(x, y, radius, 0, Math.PI * 2)
        ctx!.fill()
        // 少量柔光点模拟参考图里的 bokeh，不参与连线计算。
        if (r > 8 && (c * 7 + r * 11) % 19 === 0) {
          ctx!.fillStyle = `rgba(${crest > 0.5 ? '0, 200, 255' : '168, 85, 247'}, ${(alpha * 0.16).toFixed(3)})`
          ctx!.beginPath()
          ctx!.arc(x, y, radius * 5, 0, Math.PI * 2)
          ctx!.fill()
        }
      }
    }
    // 波峰高光线
    ctx!.lineWidth = 1.2
    for (let k = 0; k < 2; k++) {
      ctx!.strokeStyle = k === 0 ? 'rgba(0, 200, 255, 0.34)' : 'rgba(168, 85, 247, 0.26)'
      ctx!.beginPath()
      for (let c = 0; c <= 80; c++) {
        const q = c / 80
        const y = horizon + (height - horizon) * (0.18 + k * 0.14) +
          Math.sin(q * Math.PI * 2.2 + t * 0.00055 + k) * (22 + k * 14) +
          Math.sin(q * Math.PI * 4.4 - t * 0.0003) * 8
        const x = q * width
        if (c === 0) ctx!.moveTo(x, y)
        else ctx!.lineTo(x, y)
      }
      ctx!.stroke()
    }
    ctx!.restore()
  }

  function render(now: number) {
    const dt = Math.min(now - last, 48)
    last = now
    elapsed += dt
    ctx!.clearRect(0, 0, width, height)
    drawGrid(elapsed)

    for (let i = 0; i < particles.length; i++) {
      const p = particles[i]
      if (pointer.active) {
        const dx = pointer.x - p.x
        const dy = pointer.y - p.y
        const d2 = dx * dx + dy * dy
        if (d2 < 26000 && d2 > 1) {
          const f = (1 - d2 / 26000) * 0.00042 * p.depth
          p.vx += dx * f * dt * 0.016
          p.vy += dy * f * dt * 0.016
        }
      }
      // 速度阻尼，避免被鼠标扰动后持续加速
      p.vx *= 0.992
      p.vy *= 0.992
      p.x += p.vx * dt * 0.06
      p.y += p.vy * dt * 0.06
      if (p.x < -20) p.x = width + 20
      if (p.x > width + 20) p.x = -20
      if (p.y < -20) p.y = height + 20
      if (p.y > height + 20) p.y = -20

      const twinkle = 0.72 + Math.sin(elapsed * 0.0012 + p.phase) * 0.28
      const [cr, cg, cb] = palette[i % palette.length]
      const alpha = p.base * twinkle
      ctx!.beginPath()
      ctx!.fillStyle = `rgba(${cr}, ${cg}, ${cb}, ${alpha.toFixed(3)})`
      ctx!.arc(p.x, p.y, p.r, 0, Math.PI * 2)
      ctx!.fill()
      if (p.depth > 0.75) {
        ctx!.beginPath()
        ctx!.fillStyle = `rgba(${cr}, ${cg}, ${cb}, ${(alpha * 0.12).toFixed(3)})`
        ctx!.arc(p.x, p.y, p.r * 3.2, 0, Math.PI * 2)
        ctx!.fill()
      }
    }

    // 邻近粒子连线（限制密度，保证性能）
    ctx!.lineWidth = 0.6
    for (let i = 0; i < particles.length; i++) {
      const a = particles[i]
      for (let j = i + 1; j < particles.length; j++) {
        const b = particles[j]
        const dx = a.x - b.x
        const dy = a.y - b.y
        const d2 = dx * dx + dy * dy
        if (d2 < 15000) {
          ctx!.strokeStyle = `rgba(120, 145, 255, ${((1 - d2 / 15000) * 0.11).toFixed(3)})`
          ctx!.beginPath()
          ctx!.moveTo(a.x, a.y)
          ctx!.lineTo(b.x, b.y)
          ctx!.stroke()
        }
      }
    }
    frame = requestAnimationFrame(render)
  }

  resize()
  window.addEventListener('pointermove', onPointer, { passive: true })
  window.addEventListener('pointerleave', onPointerLeave)
  window.addEventListener('resize', resize)
  frame = requestAnimationFrame(render)

  return () => {
    cancelAnimationFrame(frame)
    window.removeEventListener('pointermove', onPointer)
    window.removeEventListener('pointerleave', onPointerLeave)
    window.removeEventListener('resize', resize)
    document.documentElement.classList.remove('low-motion')
  }
}

let cleanup: (() => void) | undefined

onMounted(() => {
  cleanup = init()
  media = window.matchMedia('(prefers-reduced-motion: reduce)')
  onMotionChange = () => {
    cleanup?.()
    cleanup = init()
  }
  media.addEventListener?.('change', onMotionChange)
})
onBeforeUnmount(() => {
  cleanup?.()
  if (media && onMotionChange) media.removeEventListener?.('change', onMotionChange)
})
</script>

<template>
  <div class="particle-field" aria-hidden="true">
    <canvas ref="canvasRef" />
    <div class="particle-field__band particle-field__band--a" />
    <div class="particle-field__band particle-field__band--b" />
    <div class="particle-field__band particle-field__band--c" />
  </div>
</template>

<style scoped>
.particle-field {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
}
.particle-field canvas {
  display: block;
}
.particle-field__band {
  position: absolute;
  height: 42vh;
  width: 70vw;
  border-radius: 50%;
  filter: blur(90px);
  opacity: 0.32;
  will-change: transform;
}
.particle-field__band--a {
  top: -22%;
  left: -18%;
  background: radial-gradient(ellipse, rgba(102, 85, 255, 0.55), transparent 68%);
  animation: band-drift-a 28s ease-in-out infinite;
}
.particle-field__band--b {
  top: 8%;
  right: -25%;
  background: radial-gradient(ellipse, rgba(0, 200, 255, 0.32), transparent 68%);
  animation: band-drift-b 34s ease-in-out infinite;
}
.particle-field__band--c {
  bottom: -30%;
  left: 20%;
  background: radial-gradient(ellipse, rgba(168, 85, 247, 0.36), transparent 68%);
  animation: band-drift-a 40s ease-in-out infinite reverse;
}
@keyframes band-drift-a {
  0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
  50% { transform: translate3d(9vw, 6vh, 0) rotate(12deg); }
}
@keyframes band-drift-b {
  0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
  50% { transform: translate3d(-10vw, 9vh, 0) rotate(-10deg); }
}
</style>
