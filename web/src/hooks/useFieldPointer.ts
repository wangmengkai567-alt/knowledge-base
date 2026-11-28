/**
 * 全站视觉场共享指针。
 * 流体 Shader、粒子流场、神经网络、全息装饰共用同一份坐标与速度，
 * 保证鼠标交互是同一个“物理场”，而不是几个各自为政的动画。
 */
export interface FieldPointer {
  /** CSS 像素坐标 */
  x: number
  y: number
  /** 归一化到 -1 ~ 1，中心为 0 */
  nx: number
  ny: number
  /** 每帧平滑后的指针速度 */
  vx: number
  vy: number
  active: boolean
  /** 最近一次 pointerdown 的序号，供点击波纹使用 */
  clickId: number
  clickX: number
  clickY: number
}

export const fieldPointer: FieldPointer = {
  x: 0,
  y: 0,
  nx: 0,
  ny: 0,
  vx: 0,
  vy: 0,
  active: false,
  clickId: 0,
  clickX: 0,
  clickY: 0,
}

let users = 0
let detach: (() => void) | null = null

function onMove(e: PointerEvent) {
  const dx = e.clientX - fieldPointer.x
  const dy = e.clientY - fieldPointer.y
  fieldPointer.vx = fieldPointer.vx * 0.72 + Math.max(-40, Math.min(40, dx)) * 0.28
  fieldPointer.vy = fieldPointer.vy * 0.72 + Math.max(-40, Math.min(40, dy)) * 0.28
  fieldPointer.x = e.clientX
  fieldPointer.y = e.clientY
  fieldPointer.nx = (e.clientX / window.innerWidth) * 2 - 1
  fieldPointer.ny = 1 - (e.clientY / window.innerHeight) * 2
  fieldPointer.active = true
}

function onLeave() {
  fieldPointer.active = false
  fieldPointer.vx = 0
  fieldPointer.vy = 0
}

function onDown(e: PointerEvent) {
  fieldPointer.clickId += 1
  fieldPointer.clickX = e.clientX
  fieldPointer.clickY = e.clientY
}

/** 由 AppLayout 调用一次；返回清理函数。 */
export function startFieldPointer() {
  users += 1
  if (!detach) {
    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerdown', onDown, { passive: true })
    document.addEventListener('pointerleave', onLeave)
    fieldPointer.x = window.innerWidth / 2
    fieldPointer.y = window.innerHeight / 2
    detach = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerdown', onDown)
      document.removeEventListener('pointerleave', onLeave)
    }
  }
  return () => {
    users -= 1
    if (users === 0 && detach) {
      detach()
      detach = null
    }
  }
}
