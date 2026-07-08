import { request } from './client'

export const feedbackApi = {
  create(data: { message_id: string; rating: number; category?: string; comment?: string }) {
    return request<any>('/feedback', { method: 'POST', body: JSON.stringify(data) })
  },
  listForMessage(messageId: string) {
    return request<any[]>(`/feedback/message/${messageId}`)
  },
}
