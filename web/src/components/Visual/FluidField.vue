<script setup lang="ts">
/**
 * 环境层：WebGL Fragment Shader 生成的流动极光/流体场。
 * 无外部依赖；与 ParticleField 共享 fieldPointer，鼠标会牵引流体。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { fieldPointer } from '@/hooks/useFieldPointer'

const canvasRef = ref<HTMLCanvasElement | null>(null)

const VERT = `
attribute vec2 a_position;
void main() {
  gl_Position = vec4(a_position, 0.0, 1.0);
}
`

const FRAG = `
precision mediump float;
uniform vec2 u_resolution;
uniform float u_time;
uniform vec2 u_pointer;
uniform float u_pointerOn;
uniform float u_pointerSpeed;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float value = 0.0;
  float amp = 0.5;
  for (int i = 0; i < 4; i++) {
    value += amp * noise(p);
    p *= 2.02;
    amp *= 0.5;
  }
  return value;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_resolution.xy;
  float aspect = u_resolution.x / u_resolution.y;
  vec2 p = uv * 2.0 - 1.0;
  p.x *= aspect;

  vec2 mouse = vec2(u_pointer.x * aspect, u_pointer.y);
  vec2 d = p - mouse;
  float influence = exp(-dot(d, d) * 2.6) * u_pointerOn;
  float t = u_time * 0.08;

  // 低频向量场：让极光不是直线渐变，而是持续扭曲的流体带。
  vec2 flow = vec2(
    noise(p * 1.15 + vec2(t, -t * 0.7)),
    noise(p * 1.15 + vec2(4.7 - t * 0.6, 1.3 + t))
  );
  vec2 q = p + (flow - 0.5) * 0.6 + d * influence * (0.16 + u_pointerSpeed * 0.05);
  vec2 warp = vec2(
    fbm(q * 1.6 + vec2(0.0, t * 0.7)),
    fbm(q * 1.6 + vec2(5.2, -t * 0.6))
  );
  float field = fbm(q * 1.35 + warp * 1.8 + vec2(t * 0.35, -t * 0.25));

  // 细长的高光丝带，模拟流体表面的反光。
  float ribbon = pow(
    max(0.0, sin((q.x * 1.8 + q.y * 1.1 + field * 2.4) * 3.14159 + t * 2.0)),
    12.0
  );
  float aurora = smoothstep(0.42, 0.88, field) * 0.62 + ribbon * 0.48;

  vec3 blue = vec3(0.08, 0.13, 0.58);
  vec3 violet = vec3(0.42, 0.18, 0.78);
  vec3 cyan = vec3(0.0, 0.76, 0.96);
  vec3 color = mix(blue, violet, smoothstep(0.2, 0.8, warp.x));
  color = mix(color, cyan, smoothstep(0.45, 0.9, field) * 0.7);
  color += cyan * ribbon * 0.4;
  color += vec3(0.55, 0.35, 1.0) * influence * 0.2;

  float alpha = clamp(aurora * 0.52 + influence * 0.12, 0.0, 0.6);
  gl_FragColor = vec4(color, alpha);
}
`

let cleanup: (() => void) | undefined

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return
  const gl = canvas.getContext('webgl', {
    alpha: true,
    antialias: false,
    depth: false,
    stencil: false,
    premultipliedAlpha: false,
    powerPreference: 'low-power',
  })
  if (!gl) return

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const lowEnd = (navigator.hardwareConcurrency || 4) <= 2 ||
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory !== undefined &&
    (navigator as Navigator & { deviceMemory?: number }).deviceMemory! <= 2

  function compile(type: number, source: string) {
    const shader = gl!.createShader(type)
    if (!shader) return null
    gl!.shaderSource(shader, source)
    gl!.compileShader(shader)
    if (!gl!.getShaderParameter(shader, gl!.COMPILE_STATUS)) {
      gl!.deleteShader(shader)
      return null
    }
    return shader
  }

  const vert = compile(gl!.VERTEX_SHADER, VERT)
  const frag = compile(gl!.FRAGMENT_SHADER, FRAG)
  if (!vert || !frag) {
    if (vert) gl.deleteShader(vert)
    if (frag) gl.deleteShader(frag)
    return
  }
  const program = gl.createProgram()
  if (!program) return
  gl.attachShader(program, vert)
  gl.attachShader(program, frag)
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program)
    gl.deleteShader(vert)
    gl.deleteShader(frag)
    return
  }
  gl.useProgram(program)

  const buffer = gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
  gl.bufferData(
    gl.ARRAY_BUFFER,
    new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
    gl.STATIC_DRAW,
  )
  const position = gl.getAttribLocation(program, 'a_position')
  gl.enableVertexAttribArray(position)
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0)

  const uResolution = gl.getUniformLocation(program, 'u_resolution')
  const uTime = gl.getUniformLocation(program, 'u_time')
  const uPointer = gl.getUniformLocation(program, 'u_pointer')
  const uPointerOn = gl.getUniformLocation(program, 'u_pointerOn')
  const uPointerSpeed = gl.getUniformLocation(program, 'u_pointerSpeed')

  let frame = 0
  let visible = !document.hidden
  let start = performance.now()
  let elapsed = 0
  let speed = 0
  const quality = lowEnd ? 0.28 : 0.5

  function resize() {
    if (!canvas) return
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5) * quality
    canvas.width = Math.max(1, Math.floor(window.innerWidth * dpr))
    canvas.height = Math.max(1, Math.floor(window.innerHeight * dpr))
    canvas.style.width = `${window.innerWidth}px`
    canvas.style.height = `${window.innerHeight}px`
    gl!.viewport(0, 0, canvas.width, canvas.height)
  }

  function render(now: number) {
    const dt = Math.min(now - start, 48)
    start = now
    if (!reduced) elapsed += dt
    speed += (Math.min(1, Math.hypot(fieldPointer.vx, fieldPointer.vy) / 26) - speed) * 0.08
    fieldPointer.vx *= 0.9
    fieldPointer.vy *= 0.9

    gl!.uniform2f(uResolution, canvas!.width, canvas!.height)
    gl!.uniform1f(uTime, elapsed * 0.001)
    gl!.uniform2f(uPointer, fieldPointer.nx, fieldPointer.ny)
    gl!.uniform1f(uPointerOn, fieldPointer.active ? 1 : 0)
    gl!.uniform1f(uPointerSpeed, speed)
    gl!.drawArrays(gl!.TRIANGLE_STRIP, 0, 4)

    if (!reduced && visible) frame = requestAnimationFrame(render)
  }

  function onVisibility() {
    visible = !document.hidden
    if (visible && !reduced && !frame) {
      start = performance.now()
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
    gl.deleteBuffer(buffer)
    gl.deleteProgram(program)
    gl.deleteShader(vert)
    gl.deleteShader(frag)
  }
})

onBeforeUnmount(() => cleanup?.())
</script>

<template>
  <canvas ref="canvasRef" class="fluid-field" aria-hidden="true" />
</template>

<style scoped>
.fluid-field {
  position: fixed;
  inset: 0;
  z-index: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  mix-blend-mode: screen;
  opacity: 0.72;
  filter: saturate(125%);
  will-change: opacity;
}
</style>
