import { useAuthStore } from '~/stores/authStore'

export function useAuth() {
  const authStore = useAuthStore()
  const { public: { apiBase } } = useRuntimeConfig()

  // 初始化
  authStore.init()

  async function login(username: string, password: string) {
    const res = await fetch(`${apiBase}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: '登录失败' }))
      throw new Error(err.detail || '登录失败')
    }
    const data = await res.json()
    authStore.setAuth(data.access_token, data.refresh_token, data.user)
    return data.user
  }

  async function register(username: string, email: string, password: string, displayName?: string) {
    const res = await fetch(`${apiBase}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, email, password, display_name: displayName || undefined }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: '注册失败' }))
      throw new Error(err.detail || '注册失败')
    }
    const data = await res.json()
    authStore.setAuth(data.access_token, data.refresh_token, data.user)
    return data.user
  }

  async function refreshToken() {
    if (!authStore.refreshToken) return false
    try {
      const res = await fetch(`${apiBase}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: authStore.refreshToken }),
      })
      if (!res.ok) {
        authStore.logout()
        return false
      }
      const data = await res.json()
      authStore.setAuth(data.access_token, data.refresh_token, data.user)
      return true
    } catch {
      authStore.logout()
      return false
    }
  }

  function logout() {
    authStore.logout()
  }

  // 带认证头的 fetch 封装
  async function authFetch(url: string, options: RequestInit = {}): Promise<Response> {
    const headers = {
      'Content-Type': 'application/json',
      ...authStore.authHeader(),
      ...((options.headers as Record<string, string>) || {}),
    }
    return fetch(url, { ...options, headers })
  }

  return {
    isLoggedIn: authStore.isLoggedIn,
    user: authStore.user,
    username: authStore.username,
    isSuperuser: authStore.isSuperuser,
    login,
    register,
    logout,
    refreshToken,
    authFetch,
  }
}
