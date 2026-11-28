<script setup lang="ts">
/** 首页 Hero 全息装饰：悬浮文档 + 轨道光环 + 视差。 */
import HeroKnowledgeCore from './HeroKnowledgeCore.vue'
</script>

<template>
  <div class="hero-decor" aria-hidden="true">
    <div class="hero-decor__aurora" />
    <div class="hero-decor__grid" />
    <span class="hero-decor__streak hero-decor__streak--a" />
    <span class="hero-decor__streak hero-decor__streak--b" />
    <div class="hero-decor__stage" :style="{ transform: `translate3d(calc(var(--px, 0) * 26px), calc(var(--py, 0) * 18px), 0)` }">
      <div class="hero-decor__holo-scale"><HeroKnowledgeCore /></div>
    </div>
    <span class="hero-decor__orb hero-decor__orb--a" />
    <span class="hero-decor__orb hero-decor__orb--b" />
  </div>
</template>

<style scoped>
.hero-decor {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  z-index: 0;
}
.hero-decor__aurora {
  position: absolute;
  right: -8%;
  top: -50%;
  width: 460px;
  height: 460px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(140, 120, 255, 0.34), rgba(0, 200, 255, 0.08) 45%, transparent 68%);
  filter: blur(24px);
  animation: aurora-pulse 9s ease-in-out infinite;
}
@keyframes aurora-pulse {
  0%, 100% { transform: scale(1); opacity: 0.75; }
  50% { transform: scale(1.12); opacity: 1; }
}
.hero-decor__streak {
  position: absolute;
  right: -8%;
  width: 62%;
  height: 2px;
  border-radius: 99px;
  background: linear-gradient(90deg, transparent, rgba(0, 200, 255, 0.85), rgba(168, 85, 247, 0.7), transparent);
  filter: blur(5px);
  opacity: 0.5;
  will-change: transform, opacity;
}
.hero-decor__streak--a {
  top: 26%;
  transform: rotate(-13deg);
  animation: streak-a 11s ease-in-out infinite;
}
.hero-decor__streak--b {
  top: 62%;
  width: 48%;
  transform: rotate(9deg);
  animation: streak-b 14s ease-in-out infinite;
}
@keyframes streak-a {
  0%, 100% { opacity: 0.28; transform: translate3d(0, 0, 0) rotate(-13deg); }
  50% { opacity: 0.7; transform: translate3d(-6%, 12px, 0) rotate(-13deg); }
}
@keyframes streak-b {
  0%, 100% { opacity: 0.22; transform: translate3d(0, 0, 0) rotate(9deg); }
  50% { opacity: 0.58; transform: translate3d(-10%, -14px, 0) rotate(9deg); }
}
.hero-decor__grid {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 58%;
  height: 72%;
  background-image:
    linear-gradient(rgba(140, 180, 255, 0.1) 1px, transparent 1px),
    linear-gradient(90deg, rgba(140, 180, 255, 0.1) 1px, transparent 1px);
  background-size: 34px 34px;
  mask-image: radial-gradient(ellipse at 70% 80%, #000 5%, transparent 72%);
  transform: perspective(500px) rotateX(48deg) translateY(18%);
  transform-origin: bottom;
  animation: grid-drift 14s linear infinite;
}
@keyframes grid-drift {
  from { background-position: 0 0; }
  to { background-position: 0 34px; }
}
.hero-decor__stage {
  position: absolute;
  right: 2%;
  top: 50%;
  margin-top: -160px;
  transition: transform 180ms linear;
}
.hero-decor__holo-scale {
  transform: scale(0.9);
  transform-origin: center;
  filter: drop-shadow(0 0 26px rgba(102, 85, 255, 0.26));
}
.hero-decor__orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(2px);
}
.hero-decor__orb--a {
  width: 14px;
  height: 14px;
  left: 42%;
  top: 16%;
  background: #8b7dff;
  box-shadow: 0 0 24px 6px rgba(102, 85, 255, 0.55);
  animation: orb-float 7s ease-in-out infinite;
}
.hero-decor__orb--b {
  width: 9px;
  height: 9px;
  right: 22%;
  bottom: 14%;
  background: #22d3ee;
  box-shadow: 0 0 20px 5px rgba(0, 200, 255, 0.5);
  animation: orb-float 9s ease-in-out infinite reverse;
}
@keyframes orb-float {
  0%, 100% { transform: translateY(0); opacity: 0.5; }
  50% { transform: translateY(-18px); opacity: 1; }
}
@media (min-width: 1401px) and (max-width: 1500px) {
  .hero-decor__stage { right: -2%; }
  .hero-decor__holo-scale { transform: scale(0.8); }
}
@media (min-width: 1201px) and (max-width: 1400px) {
  .hero-decor__stage { right: -8%; }
  .hero-decor__holo-scale { transform: scale(0.72); }
}
@media (min-width: 1101px) and (max-width: 1200px) {
  .hero-decor__stage { right: -12%; opacity: 0.85; }
  .hero-decor__holo-scale { transform: scale(0.62); }
}
@media (max-width: 1100px) {
  .hero-decor__stage { display: none; }
}
@media (max-width: 900px) {
  .hero-decor__grid { opacity: 0.4; }
}
</style>
