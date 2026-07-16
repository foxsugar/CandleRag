// 统一 API 客户端：相对路径 /api/v1，由 Vite 代理 / nginx 转发到 FastAPI。
const BASE = '/api/v1'

const TOKEN_KEY = 'rag_access_token'
const REFRESH_KEY = 'rag_refresh_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}
export function setTokens(access: string, refresh?: string) {
  localStorage.setItem(TOKEN_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
}
export function clearTokens() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function tryRefresh(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH_KEY)
  if (!refresh) return false
  try {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!res.ok) {
      clearTokens()
      return false
    }
    const data: any = await res.json()
    setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    clearTokens()
    return false
  }
}

function redirectLogin() {
  clearTokens()
  if (location.pathname !== '/login') {
    location.href = '/login'
  }
}

export async function request<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const url = path.startsWith('http') ? path : `${BASE}${path}`
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  }
  if (!headers['Content-Type'] && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(url, { ...options, headers })
  if (!res.ok) {
    if (res.status === 401) {
      // access token 失效：尝试用 refresh token 刷新并重试一次
      const refreshed = await tryRefresh()
      if (refreshed) {
        const newToken = getToken()
        if (newToken) headers['Authorization'] = `Bearer ${newToken}`
        const res2 = await fetch(url, { ...options, headers })
        if (res2.ok) {
          const ct2 = res2.headers.get('content-type') || ''
          if (ct2.includes('application/json')) return (await res2.json()) as T
          return (await res2.text()) as unknown as T
        }
      }
      // 刷新失败或重试仍失败 → 跳转登录
      redirectLogin()
      throw new ApiError('登录已过期，请重新登录', 401)
    }
    let msg = `请求失败 (${res.status})`
    try {
      const data = await res.json()
      msg = data.detail || msg
    } catch {
      /* ignore */
    }
    throw new ApiError(msg, res.status)
  }
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) return (await res.json()) as T
  return (await res.text()) as unknown as T
}

export function getBase(): string {
  return BASE
}
