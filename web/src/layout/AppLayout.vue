<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import AppHeader from './AppHeader.vue'
import AppSidebar from './AppSidebar.vue'
import FluidField from '@/components/Visual/FluidField.vue'
import ParticleField from '@/components/Visual/ParticleField.vue'
import { startFieldPointer } from '@/hooks/useFieldPointer'
import { useUserStore } from '@/stores/user'

const user = useUserStore()
let stopPointer: (() => void) | undefined

onMounted(() => {
  stopPointer = startFieldPointer()
  user.fetchMe()
})
onBeforeUnmount(() => stopPointer?.())
</script>

<template>
  <div class="app-shell">
    <FluidField />
    <ParticleField />
    <AppHeader />
    <div class="app-shell__body">
      <AppSidebar />
      <main class="app-shell__content">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  position: relative;
  display: flex;
  height: 100%;
  min-height: 100vh;
  flex-direction: column;
  background: transparent;
}
.app-shell > :not(.particle-field):not(.fluid-field) {
  position: relative;
  z-index: 1;
}
.app-shell__body {
  display: flex;
  min-height: 0;
  flex: 1;
  overflow: hidden;
}
.app-shell__content {
  min-width: 0;
  flex: 1;
  overflow-y: auto;
  background: transparent;
}
.page-enter-active,
.page-leave-active {
  transition:
    opacity 220ms cubic-bezier(0.16, 1, 0.3, 1),
    transform 220ms cubic-bezier(0.16, 1, 0.3, 1);
}
.page-enter-from {
  opacity: 0;
  transform: translateY(8px);
}
.page-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
