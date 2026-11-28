<script setup lang="ts">
/**
 * AI Data Universe 中景：Curl-Noise 风格粒子流场 + 神经网络 + 动态网格 + 点击波纹。
 * 单个 Canvas 2D 统一渲染，不创建 DOM 粒子；与 FluidField 共享同一个指针场。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { fieldPointer } from '@/hooks/useFieldPointer'

const canvasRef = ref<HTMLCanvasElement | null>(null)
let cleanup: (() => void) | undefined

interface Particle {
  x: number
  y: number
  px: number
  py: number
  vx: number
  vy: number
  size: number
  depth: number
  phase: number
  color: number
  life: number
  maxLife: number
}

interface Node {
  x: number
  y: number
  vx: number
  vy: number
  depth: number
  phase: number
  pulse: number
  color: number
}

interface Edge {
  a: number
  b: number
  phase: number
  speed: number
}

interface Ripple {
  x: number
  y: number
  age: number
}

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d', { alpha: true })
  if (!ctx) return

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const lowEnd = (navigator.hardwareConcurrency || 4) <= 2 ||
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory !== undefined &&
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory! <= 2

  let width = 0
  let height = 0
  let dpr = 1
  let particles: Particle[] = []
  let nodes: Node[] = []
  let edges: Edge[] = []
  const ripples: Ripple[] = []
  let lastClick = fieldPointer.clickId
  let frame = 0
  let visible = !document.hidden
  let last = performance.now()
  let time = 0

  const palette = [
    [102, 85, 255],
    [0, 200, 255],
    [168, 85, 247],
    [34, 211, 238],
  ] as const

  /** 解析式标量场，用有限差分求旋度，得到无散度的 Curl-Noise 风格流场。 */
  function scalarField(x: number, y: number, t: number) {
    return Math.sin(x * 0.9 + Math.cos(y * 0.75 + t * 0.35) * 1.7 + t * 0.22) +
      Math.cos(y * 0.85 - Math.sin(x * 0.65 - t * 0.28) * 1.5 - t * 0.16)
  }

  function curl(x: number, y: number, t: number) {
    const e = 18
    const nx = scalarField(x, y + e, t) - scalarField(x, y - e, t)
    const ny = scalarField(x + e, y, t) - scalarField(x - e, y, t)
    const len = Math.hypot(nx, ny) || 1
    return { x: nx / len, y: -ny / len }
  }

  function spawnParticle(from?: { x: number; y: number }): Particle {
    const depth = 0.3 + Math.random() * 0.7
    const x = from ? from.x : Math.random() * width
    const y = from ? from.y : Math.random() * height
    return {
      x,
      y,
      px: x,
      py: y,
      vx: 0,
      vy: 0,
      size: (0.5 + Math.random() * 1.25) * depth,
      depth,
      phase: Math.random() * Math.PI * 2,
      color: Math.floor(Math.random() * palette.length),
      life: 0,
      maxLife: 3200 + Math.random() * 5200,
    }
  }

  function buildNetwork() {
    nodes = []
    const count = lowEnd ? 14 : 22
    const cx = width * 0.58
    const cy = height * 0.42
    const radius = Math.min(width, height) * 0.44
    for (let i = 0; i < count; i++) {
      const golden = i * 2.399963
      const r = radius * Math.sqrt((i + 0.6) / count)
      nodes.push({
        x: cx + Math.cos(golden) * r * 1.5,
        y: cy + Math.sin(golden) * r * 0.85,
        vx: 0,
        vy: 0,
        depth: 0.35 + ((i * 7) % 10) / 14,
        phase: i * 0.73,
        pulse: 0,
        color: i % palette.length,
      })
    }
    edges = []
    const seen = new Set<string>()
    for (let i = 0; i < nodes.length; i++) {
      const nearest = nodes
        .map((node, j) => ({ j, d: Math.hypot(node.x - nodes[i].x, node.y - nodes[i].y) }))
        .filter((item) => item.j !== i)
        .sort((a, b) => a.d - b.d)
        .slice(0, lowEnd ? 2 : 3)
      for (const item of nearest) {
        const key = i < item.j ? `${i}-${item.j}` : `${item.j}-${i}`
        if (seen.has(key)) continue
        seen.add(key)
        edges.push({ a: i, b: item.j, phase: Math.random(), speed: 0.00016 + Math.random() * 0.00022 })
      }
    }
  }

  function resize() {
    if (!canvas) return
    width = window.innerWidth
    height = window.innerHeight
    dpr = Math.min(window.devicePixelRatio || 1, 1.6)
    canvas.width = Math.floor(width * dpr)
    canvas.height = Math.floor(height * dpr)
    canvas.style.width = `${width}px`
    canvas.style.height = `${height}px`
    ctx!.setTransform(dpr, 0, 0, dpr, 0, 0)

    const count = lowEnd
      ? Math.min(110, Math.floor((width * height) / 18000))
      : Math.min(220, Math.max(110, Math.floor((width * height) / 8500)))
    particles = Array.from({ length: count }, () => spawnParticle())
    buildNetwork()
  }

  function drawMesh() {
    const horizon = height * 0.64
    const rows = lowEnd ? 10 : 14
    const cols = lowEnd ? 30 : Math.max(36, Math.min(56, Math.floor(width / 26)))
    const meshX: number[][] = []
    const meshY: number[][] = []
    for (let r = 0; r < rows; r++) {
      const p = r / (rows - 1)
      const rowX: number[] = []
      const rowY: number[] = []
      for (let c = 0; c <= cols; c++) {
        const q = c / cols
        let x = q * width + Math.sin(time * 0.0004 + q * 6 + p * 3) * (2 + p * 9)
        let y = horizon + p * p * (height - horizon) * 1.2 +
          Math.sin(q * Math.PI * 2.4 + time * 0.00055 + p * 2.5) * (12 + p * 42) +
          Math.sin(q * Math.PI * 4.8 - time * 0.00032) * (3 + p * 10)
        if (fieldPointer.active) {
          const dx = x - fieldPointer.x
          const dy = y - fieldPointer.y
          const d2 = dx * dx + dy * dy
          const influence = Math.exp(-d2 / 52000)
          x += dx * influence * 0.1
          y += dy * influence * 0.16
        }
        rowX.push(x)
        rowY.push(y)
      }
      meshX.push(rowX)
      meshY.push(rowY)
    }

    ctx!.save()
    ctx!.lineWidth = 0.7
    for (let r = 0; r < rows; r++) {
      const p = r / (rows - 1)
      ctx!.strokeStyle = `rgba(92, 168, 255, ${(0.03 + p * 0.085).toFixed(3)})`
      ctx!.beginPath()
      ctx!.moveTo(meshX[r][0], meshY[r][0])
      for (let c = 1; c <= cols; c++) ctx!.lineTo(meshX[r][c], meshY[r][c])
      ctx!.stroke()
    }
    for (let c = 0; c <= cols; c += 3) {
      ctx!.strokeStyle = 'rgba(92, 150, 250, 0.04)'
      ctx!.beginPath()
      ctx!.moveTo(meshX[0][c], meshY[0][c])
      for (let r = 1; r < rows; r++) ctx!.lineTo(meshX[r][c], meshY[r][c])
      ctx!.stroke()
    }
    ctx!.globalCompositeOperation = 'lighter'
    for (let r = 0; r < rows; r++) {
      const p = r / (rows - 1)
      for (let c = 0; c <= cols; c++) {
        const crest = (Math.sin((c / cols) * Math.PI * 2.4 + time * 0.00055 + p * 2.5) + 1) / 2
        const alpha = 0.07 + p * 0.25 + crest * 0.18
        ctx!.fillStyle = `rgba(${Math.floor(90 + crest * 70)}, ${Math.floor(160 + crest * 70)}, 255, ${alpha.toFixed(3)})`
        ctx!.beginPath()
        ctx!.arc(meshX[r][c], meshY[r][c], 0.55 + p * 0.95 + crest * 0.4, 0, Math.PI * 2)
        ctx!.fill()
      }
    }
    ctx!.globalCompositeOperation = 'source-over'
    ctx!.restore()
  }

  function updateParticles(dt: number) {
    const seconds = dt * 0.001
    for (let i = 0; i < particles.length; i++) {
      const p = particles[i]
      p.px = p.x
      p.py = p.y
      p.life += dt

      const flow = curl(p.x, p.y, time * 0.00012)
      const speed = (12 + p.depth * 34) * seconds
      p.vx += (flow.x * speed - p.vx) * 0.08
      p.vy += (flow.y * speed - p.vy) * 0.08

      if (fieldPointer.active) {
        const dx = p.x - fieldPointer.x
        const dy = p.y - fieldPointer.y
        const d2 = dx * dx + dy * dy
        if (d2 < 52000 && d2 > 1) {
          const dist = Math.sqrt(d2)
          const force = (1 - dist / 228) * (0.9 + p.depth)
          // 切向涡旋 + 轻微排斥，让指针像在搅动流体。
          p.vx += (-dy / dist * 1.6 + dx / dist * 0.7) * force
          p.vy += (dx / dist * 1.6 + dy / dist * 0.7) * force
          p.vx += fieldPointer.vx * 0.004 * force
          p.vy += fieldPointer.vy * 0.004 * force
        }
      }

      for (const ripple of ripples) {
        const dx = p.x - ripple.x
        const dy = p.y - ripple.y
        const dist = Math.hypot(dx, dy) || 1
        const ring = Math.abs(dist - ripple.age * 0.42)
        if (ring < 26 && dist > 1) {
          const force = (1 - ring / 26) * 1.4 * (1 - ripple.age / 1400)
          p.vx += (dx / dist) * force
          p.vy += (dy / dist) * force
        }
      }

      p.x += p.vx
      p.y += p.vy

      if (p.x < -24 || p.x > width + 24 || p.y < -24 || p.y > height + 24 || p.life > p.maxLife) {
        particles[i] = spawnParticle()
      }
    }
  }

  function drawParticles() {
    ctx!.save()
    ctx!.globalCompositeOperation = 'lighter'
    for (const p of particles) {
      const [r, g, b] = palette[p.color]
      const twinkle = 0.65 + Math.sin(time * 0.0014 + p.phase) * 0.35
      const alpha = Math.min(0.85, (0.12 + p.depth * 0.38) * twinkle)
      ctx!.strokeStyle = `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`
      ctx!.lineWidth = p.size
      ctx!.beginPath()
      ctx!.moveTo(p.px, p.py)
      ctx!.lineTo(p.x, p.y)
      ctx!.stroke()
      if (p.depth > 0.72) {
        ctx!.fillStyle = `rgba(${r}, ${g}, ${b}, ${(alpha * 0.16).toFixed(3)})`
        ctx!.beginPath()
        ctx!.arc(p.x, p.y, p.size * 4.5, 0, Math.PI * 2)
        ctx!.fill()
      }
    }
    ctx!.restore()
  }

  function updateAndDrawNetwork(dt: number) {
    for (let i = 0; i < nodes.length; i++) {
      const node = nodes[i]
      const flow = curl(node.x, node.y, time * 0.00008)
      node.vx += (flow.x * 0.16 - node.vx) * 0.02
      node.vy += (flow.y * 0.12 - node.vy) * 0.02
      if (fieldPointer.active) {
        const dx = node.x - fieldPointer.x
        const dy = node.y - fieldPointer.y
        const d2 = dx * dx + dy * dy
        if (d2 < 42000 && d2 > 1) {
          const dist = Math.sqrt(d2)
          const force = (1 - dist / 205) * 0.5
          node.vx += (dx / dist) * force
          node.vy += (dy / dist) * force
        }
      }
      node.x += node.vx
      node.y += node.vy
      if (node.x < 20) node.x = width - 20
      if (node.x > width - 20) node.x = 20
      if (node.y < 20) node.y = height - 20
      if (node.y > height - 20) node.y = 20

      node.pulse = Math.pow(Math.max(0, Math.sin(time * 0.0011 + node.phase)), 8)
      if (node.pulse > 0.92 && !reduced && particles.length < 280 && Math.random() < 0.02) {
        particles.push(spawnParticle(node))
      }
    }

    ctx!.save()
    ctx!.globalCompositeOperation = 'lighter'
    for (const edge of edges) {
      const a = nodes[edge.a]
      const b = nodes[edge.b]
      if (!a || !b) continue
      const distance = Math.hypot(a.x - b.x, a.y - b.y)
      if (distance > Math.min(width, height) * 0.55) continue
      const strength = 1 - distance / (Math.min(width, height) * 0.55)
      const [r, g, bCol] = palette[(a.color + b.color) % palette.length]
      ctx!.strokeStyle = `rgba(${r}, ${g}, ${bCol}, ${(0.035 + strength * 0.075).toFixed(3)})`
      ctx!.lineWidth = 0.7
      ctx!.beginPath()
      ctx!.moveTo(a.x, a.y)
      ctx!.lineTo(b.x, b.y)
      ctx!.stroke()

      if (!reduced) {
        edge.phase = (edge.phase + dt * edge.speed) % 1
        const x = a.x + (b.x - a.x) * edge.phase
        const y = a.y + (b.y - a.y) * edge.phase
        ctx!.fillStyle = `rgba(${r}, ${g}, ${bCol}, ${(0.18 + strength * 0.5).toFixed(3)})`
        ctx!.beginPath()
        ctx!.arc(x, y, 1.2 + strength, 0, Math.PI * 2)
        ctx!.fill()
      }
    }

    for (const node of nodes) {
      const [r, g, b] = palette[node.color]
      const radius = 1.4 + node.depth * 1.8 + node.pulse * 3
      ctx!.fillStyle = `rgba(${r}, ${g}, ${b}, ${(0.25 + node.pulse * 0.6).toFixed(3)})`
      ctx!.beginPath()
      ctx!.arc(node.x, node.y, radius, 0, Math.PI * 2)
      ctx!.fill()
      ctx!.fillStyle = `rgba(${r}, ${g}, ${b}, ${(0.05 + node.pulse * 0.16).toFixed(3)})`
      ctx!.beginPath()
      ctx!.arc(node.x, node.y, radius * 5, 0, Math.PI * 2)
      ctx!.fill()
    }
    ctx!.restore()
  }

  function drawRipples(dt: number) {
    for (let i = ripples.length - 1; i >= 0; i--) {
      const ripple = ripples[i]
      ripple.age += dt
      if (ripple.age > 1400) {
        ripples.splice(i, 1)
        continue
      }
      const progress = ripple.age / 1400
      ctx!.save()
      ctx!.globalCompositeOperation = 'lighter'
      ctx!.strokeStyle = `rgba(0, 200, 255, ${((1 - progress) * 0.45).toFixed(3)})`
      ctx!.lineWidth = 2 - progress
      ctx!.beginPath()
      ctx!.arc(ripple.x, ripple.y, progress * 520, 0, Math.PI * 2)
      ctx!.stroke()
      ctx!.strokeStyle = `rgba(168, 85, 247, ${((1 - progress) * 0.22).toFixed(3)})`
      ctx!.beginPath()
      ctx!.arc(ripple.x, ripple.y, progress * 360, 0, Math.PI * 2)
      ctx!.stroke()
      ctx!.restore()
    }
  }

  function render(now: number) {
    const dt = Math.min(now - last, 48)
    last = now
    if (!reduced) time += dt

    if (fieldPointer.clickId !== lastClick) {
      lastClick = fieldPointer.clickId
      ripples.push({ x: fieldPointer.clickX, y: fieldPointer.clickY, age: 0 })
    }

    ctx!.clearRect(0, 0, width, height)
    drawMesh()
    if (!reduced) updateParticles(dt)
    drawParticles()
    updateAndDrawNetwork(dt)
    drawRipples(dt)

    if (!reduced && visible) frame = requestAnimationFrame(render)
  }

  function onVisibility() {
    visible = !document.hidden
    if (visible && !reduced && !frame) {
      last = performance.now()
      frame = requestAnimationFrame(render)
    } else if (!visible && frame) {
      cancelAnimationFrame(frame)
      frame = 0
    }
  }

  resize()
  window.addEventListener('resize', resize)
  document.addEventListener('visibilitychange', onVisibility)
  frame = requestAnimationFrame(render)

  cleanup = () => {
    if (frame) cancelAnimationFrame(frame)
    window.removeEventListener('resize', resize)
    document.removeEventListener('visibilitychange', onVisibility)
  }
})

onBeforeUnmount(() => cleanup?.())
</script>

<template>
  <canvas ref="canvasRef" class="particle-field" aria-hidden="true" />
</template>

<style scoped>
.particle-field {
  position: fixed;
  inset: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  will-change: opacity;
}
</style>
