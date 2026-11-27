<script setup lang="ts">
/** 全息悬浮文档：可复用的装饰性视觉元素（不含业务数据，不阻塞交互）。 */
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })
</script>

<template>
  <div class="holo-stage" :class="{ 'holo-stage--compact': compact }" aria-hidden="true">
    <div class="holo-pedestal" />
    <div class="holo-ring holo-ring--a" />
    <div class="holo-ring holo-ring--b" />
    <div class="holo-ring holo-ring--c" />
    <div class="holo-doc holo-doc--main">
      <div class="holo-doc__head">
        <span class="holo-doc__logo">AI</span>
        <span class="holo-doc__bars"><i /><i /><i /></span>
      </div>
      <div class="holo-doc__lines">
        <i /><i /><i /><i /><i />
      </div>
      <div class="holo-doc__chart">
        <span /><span /><span /><span /><span /><span /><span />
      </div>
    </div>
    <div class="holo-doc holo-doc--mini holo-doc--left">
      <span class="holo-doc__mini-icon">&lt;/&gt;</span>
      <i /><i /><i />
    </div>
    <div class="holo-doc holo-doc--mini holo-doc--right">
      <span class="holo-doc__mini-icon">▤</span>
      <i /><i />
    </div>
    <div class="holo-doc holo-doc--mini holo-doc--top holo-doc--violet">
      <span class="holo-doc__mini-icon">◇</span>
      <i /><i /><i />
    </div>
    <div class="holo-doc holo-doc--mini holo-doc--bottom holo-doc--cyan">
      <span class="holo-doc__mini-icon">▦</span>
      <i /><i />
    </div>
    <div class="holo-doc holo-doc--mini holo-doc--far holo-doc--mint">
      <span class="holo-doc__mini-icon">⌘</span>
      <i /><i />
    </div>
    <span class="holo-spark" style="left: 14%; top: 22%; animation-delay: -1s" />
    <span class="holo-spark" style="right: 18%; top: 34%; animation-delay: -3.4s" />
    <span class="holo-spark" style="left: 32%; bottom: 20%; animation-delay: -5.1s" />
    <span class="holo-spark" style="right: 28%; bottom: 14%; animation-delay: -2.2s" />
  </div>
</template>

<style scoped>
.holo-stage {
  width: 340px;
  height: 300px;
  perspective: 900px;
}
.holo-stage--compact {
  width: 220px;
  height: 190px;
  transform: scale(0.82);
  transform-origin: center right;
}
.holo-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  border-radius: 50%;
  transform-style: preserve-3d;
}
.holo-ring--a { width: 290px; height: 290px; margin: -145px 0 0 -145px; }
.holo-ring--b { width: 232px; height: 232px; margin: -116px 0 0 -116px; }
.holo-ring--c { width: 180px; height: 180px; margin: -90px 0 0 -90px; }
.holo-pedestal {
  left: 12%;
  right: 12%;
  bottom: 6%;
  height: 60px;
}
.holo-doc {
  position: absolute;
  overflow: hidden;
}
.holo-doc--main {
  width: 176px;
  height: 208px;
  left: 50%;
  top: 50%;
  margin: -104px 0 0 -88px;
  padding: 14px;
  animation-delay: -1.4s;
  border-color: rgba(180, 220, 255, 0.65) !important;
  box-shadow:
    0 22px 60px rgba(0, 0, 0, 0.42),
    0 0 46px rgba(102, 85, 255, 0.42),
    0 0 18px rgba(0, 200, 255, 0.3),
    inset 0 1px 0 rgba(230, 245, 255, 0.32) !important;
}
.holo-doc--mini {
  width: 72px;
  height: 92px;
  padding: 10px;
  border-radius: 12px;
  animation-duration: 7.5s;
}
.holo-doc--left {
  left: 5%;
  top: 30%;
  animation-delay: -3.1s;
}
.holo-doc--right {
  right: 4%;
  bottom: 24%;
  animation-delay: -4.7s;
}
.holo-doc--top {
  left: 32%;
  top: 2%;
  width: 66px;
  height: 80px;
  animation-delay: -2.4s;
}
.holo-doc--bottom {
  left: 18%;
  bottom: 4%;
  width: 68px;
  height: 78px;
  animation-delay: -5.4s;
}
.holo-doc--far {
  right: -2%;
  top: 10%;
  width: 62px;
  height: 74px;
  animation-delay: -6.2s;
}
.holo-doc--violet {
  border-color: rgba(168, 85, 247, 0.5) !important;
  box-shadow: 0 0 26px rgba(168, 85, 247, 0.34) !important;
  background: linear-gradient(150deg, rgba(120, 60, 200, 0.34), rgba(30, 18, 76, 0.62)) !important;
}
.holo-doc--cyan {
  border-color: rgba(0, 200, 255, 0.48) !important;
  box-shadow: 0 0 26px rgba(0, 200, 255, 0.3) !important;
  background: linear-gradient(150deg, rgba(20, 130, 190, 0.34), rgba(12, 40, 88, 0.62)) !important;
}
.holo-doc--mint {
  border-color: rgba(45, 212, 191, 0.44) !important;
  box-shadow: 0 0 24px rgba(45, 212, 191, 0.26) !important;
  background: linear-gradient(150deg, rgba(16, 130, 120, 0.3), rgba(12, 40, 76, 0.62)) !important;
}
.holo-pedestal {
  left: 6%;
  right: 6%;
  bottom: 2%;
  height: 72px;
  background: radial-gradient(ellipse at 50% 58%, rgba(210, 245, 255, 0.8), rgba(0, 200, 255, 0.42) 22%, rgba(102, 85, 255, 0.32) 48%, transparent 74%);
  filter: blur(5px);
}
.holo-doc__head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.holo-doc__logo {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: linear-gradient(145deg, #8b7dff, #6655ff);
  color: #fff;
  font-size: 10px;
  font-weight: 800;
  box-shadow: 0 0 16px rgba(102, 85, 255, 0.5);
}
.holo-doc__bars { display: flex; flex-direction: column; gap: 4px; flex: 1; }
.holo-doc__bars i { height: 3px; border-radius: 99px; background: rgba(180, 205, 255, 0.42); }
.holo-doc__bars i:last-child { width: 60%; }
.holo-doc__lines { display: flex; flex-direction: column; gap: 7px; }
.holo-doc__lines i {
  height: 5px;
  border-radius: 99px;
  background: linear-gradient(90deg, rgba(180, 205, 255, 0.42), rgba(180, 205, 255, 0.08));
}
.holo-doc__lines i:nth-child(3) { width: 78%; }
.holo-doc__lines i:nth-child(5) { width: 60%; }
.holo-doc__chart {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 14px;
  height: 46px;
  display: flex;
  align-items: flex-end;
  gap: 5px;
  opacity: 0.75;
}
.holo-doc__chart span {
  flex: 1;
  border-radius: 3px 3px 0 0;
  background: linear-gradient(180deg, rgba(0, 200, 255, 0.7), rgba(102, 85, 255, 0.12));
  animation: chart-breathe 3.4s ease-in-out infinite;
}
.holo-doc__chart span:nth-child(1) { height: 46%; animation-delay: -0.2s; }
.holo-doc__chart span:nth-child(2) { height: 72%; animation-delay: -0.8s; }
.holo-doc__chart span:nth-child(3) { height: 38%; animation-delay: -1.4s; }
.holo-doc__chart span:nth-child(4) { height: 92%; animation-delay: -2s; }
.holo-doc__chart span:nth-child(5) { height: 58%; animation-delay: -2.6s; }
.holo-doc__chart span:nth-child(6) { height: 78%; animation-delay: -3.1s; }
.holo-doc__chart span:nth-child(7) { height: 44%; animation-delay: -3.6s; }
@keyframes chart-breathe {
  0%, 100% { transform: scaleY(0.8); opacity: 0.7; }
  50% { transform: scaleY(1); opacity: 1; }
}
.holo-doc__mini-icon {
  display: block;
  color: #a8c8ff;
  font-size: 16px;
  margin-bottom: 12px;
}
.holo-doc__mini i {
  display: block;
  height: 4px;
  border-radius: 99px;
  background: rgba(180, 205, 255, 0.32);
  margin-bottom: 8px;
}
.holo-doc__mini i:last-child { width: 60%; }
</style>
