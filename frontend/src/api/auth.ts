import { request } from './client'

export interface UserInfo {
  id: string
  username: string
  email: string
  display_name: string
  avatar?: string
  is_active: boolean
  is_superuser: boolean
  memory_enabled: boolean
  created_at?: string
  last_login_at?: string
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  user: UserInfo
}

export const authApi = {
  async register(data: { username: string; email: string; password: string; display_name?: string }) {
    return request<TokenResponse>('/auth/register', { method: 'POST', body: JSON.stringify(data) })
  },
  async login(data: { username: string; password: string }) {
    return request<TokenResponse>('/auth/login', { method: 'POST', body: JSON.stringify(data) })
  },
  async refresh(refresh_token: string) {
    return request<TokenResponse>('/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token }) })
  },
  async me() {
    return request<UserInfo>('/auth/me')
  },
  async updateMe(data: { display_name?: string; email?: string }) {
    return request<UserInfo>('/auth/me', { method: 'PUT', body: JSON.stringify(data) })
  },
  async changePassword(data: { old_password: string; new_password: string }) {
    return request<{ message: string }>('/auth/me/password', { method: 'PUT', body: JSON.stringify(data) })
  },
}
