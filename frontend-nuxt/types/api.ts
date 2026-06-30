export interface ApiResponse<T> {
  items?: T[]
  total?: number
  message?: string
}

export interface ErrorResponse {
  detail: string
}
