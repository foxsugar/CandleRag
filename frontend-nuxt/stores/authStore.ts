import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useAuthStore = defineStore('auth', () => {
  // 状态
  const token = ref<string | null>(null)
  const refreshToken = ref<string | null>(null)
  const user = ref<{
    id: string
    username: string
    email: string
    displayName?: string
    isSuperuser: boolean
  } | null>(null)

  // 计算属性
  const isLoggedIn = computed(() => !!token.value && !!user.value)
  const username = computed(() => user.value?.displayName || user.value?.username || '')
  const isSuperuser = computed(() => user.value?.isSuperuser || false)

  // 初始化 - 从 localStorage 恢复
  function init() {
    const savedToken = localStorage.getItem('auth_token')
    const savedRefresh = localStorage.getItem('auth_refresh_token')
    const savedUser = localStorage.getItem('auth_user')
    if (savedToken && savedUser) {
      token.value = savedToken
      refreshToken.value = savedRefresh
      user.value = JSON.parse(savedUser)
    }
  }

  // 登录
  function setAuth(accessToken: string, refreshTkn: string, userData: any) {
    token.value = accessToken
    refreshToken.value = refreshTkn
    user.value = {
      id: userData.id,
      username: userData.username,
      email: userData.email,
      displayName: userData.display_name,
      isSuperuser: userData.is_superuser,
    }
    localStorage.setItem('auth_token', accessToken)
    localStorage.setItem('auth_refresh_token', refreshTkn)
    localStorage.setItem('auth_user', JSON.stringify(user.value))
  }

  // 登出
  function logout() {
    token.value = null
    refreshToken.value = null
    user.value = null
    localStorage.removeItem('auth_token')
    localStorage.removeItem('auth_refresh_token')
    localStorage.removeItem('auth_user')
  }

  // 获取认证头
  function authHeader(): Record<string, string> {
    if (token.value) {
      return { Authorization: `Bearer ${token.value}` }
    }
    return {}
  }

  return {
    token, refreshToken, user,
    isLoggedIn, username, isSuperuser,
    init, setAuth, logout, authHeader,
  }
})
