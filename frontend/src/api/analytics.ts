import { request } from './client'

export const analyticsApi = {
  overview() {
    return request<any>('/analytics/overview')
  },
  daily() {
    return request<{ daily_data: any[] }>('/analytics/daily')
  },
  models() {
    return request<{ model_usage: { model: string; count: number }[] }>('/analytics/models')
  },
  feedback() {
    return request<any>('/analytics/feedback')
  },
  feedbackStats() {
    return request<any>('/feedback/stats')
  },
}
