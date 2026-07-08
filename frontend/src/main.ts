import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'
import { clickOutside } from './directives/clickOutside'
import './styles/main.css'

// 初始化主题（light / dark）
const savedTheme = localStorage.getItem('rag_theme') || 'light'
document.documentElement.setAttribute('data-theme', savedTheme)

createApp(App).use(createPinia()).use(router).directive('click-outside', clickOutside).mount('#app')
