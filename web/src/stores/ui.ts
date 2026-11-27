import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useUiStore = defineStore('ui', () => {
  const sidebarCollapsed = ref<boolean>(localStorage.getItem('sidebar_collapsed') === '1')
  const commandPaletteOpen = ref(false)
  const mobileSidebarOpen = ref(false)
  const theme = ref<'dark' | 'light'>(
    (document.documentElement.getAttribute('data-theme') as 'dark' | 'light') || 'dark',
  )

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
    localStorage.setItem('sidebar_collapsed', sidebarCollapsed.value ? '1' : '0')
  }

  function toggleMobileSidebar() {
    mobileSidebarOpen.value = !mobileSidebarOpen.value
  }

  function closeMobileSidebar() {
    mobileSidebarOpen.value = false
  }

  function applyTheme(next: 'dark' | 'light') {
    theme.value = next
    document.documentElement.setAttribute('data-theme', next)
    localStorage.setItem('ui_theme', next)
  }

  function toggleTheme() {
    applyTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  return {
    sidebarCollapsed,
    commandPaletteOpen,
    mobileSidebarOpen,
    theme,
    toggleSidebar,
    toggleMobileSidebar,
    closeMobileSidebar,
    applyTheme,
    toggleTheme,
  }
})
