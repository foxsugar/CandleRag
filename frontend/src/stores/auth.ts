import { defineStore } from 'pinia'
import { ref } from 'vue'
import { authApi, type UserInfo } from '@/api/auth'
import { setTokens, clearTokens, getToken } from '@/api/client'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(getToken())
  const user = ref<UserInfo | null>(null)
  const initialized = ref(false)

  async function login(username: string, password: string) {
    const res = await authApi.login({ username, password })
    token.value = res.access_token
    setTokens(res.access_token, res.refresh_token)
    user.value = res.user
  }

  async function register(payload: { username: string; email: string; password: string; display_name?: string }) {
    const res = await authApi.register(payload)
    token.value = res.access_token
    setTokens(res.access_token, res.refresh_token)
    user.value = res.user
  }

  async function fetchMe() {
    if (!token.value) return
    try {
      user.value = await authApi.me()
    } catch {
      logout()
    }
  }

  async function init() {
    if (initialized.value) return
    initialized.value = true
    await fetchMe()
  }

  function logout() {
    user.value = null
    token.value = null
    clearTokens()
  }

  return { token, user, initialized, login, register, fetchMe, init, logout }
})
