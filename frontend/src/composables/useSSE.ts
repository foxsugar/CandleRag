import { getToken } from '@/api/client'

interface SSEHandlers {
  onThinking?: (data: any) => void
  onToolCall?: (data: any) => void
  onChunk?: (text: string) => void
  onDone?: (data: any) => void
  onError?: (error: Error) => void
}

// SSE 流式连接封装（纯前端 fetch + ReadableStream，无需后端渲染）
export function useSSE() {
  const decoder = new TextDecoder()

  function connect(url: string, body: Record<string, unknown>, handlers: SSEHandlers): AbortController {
    const controller = new AbortController()
    let currentEvent = ''
    let finished = false

    const fireDone = (data: any) => {
      if (finished) return
      finished = true
      handlers.onDone?.(data)
    }

    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`

    fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          let msg = `HTTP ${response.status}`
          try {
            const data = await response.json()
            msg = data.detail || msg
          } catch {
            /* ignore */
          }
          throw new Error(msg)
        }
        const reader = response.body!.getReader()
        let buffer = ''

        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''

          for (const line of lines) {
            if (line.startsWith('event:')) {
              currentEvent = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              const dataStr = line.slice(5).trim()
              if (!dataStr) {
                currentEvent = ''
                continue
              }
              try {
                const data = JSON.parse(dataStr)
                switch (currentEvent) {
                  case 'thinking':
                    handlers.onThinking?.(data)
                    break
                  case 'tool_call':
                    handlers.onToolCall?.(data)
                    break
                  case 'chunk':
                    handlers.onChunk?.(data.text || '')
                    break
                  case 'done':
                    fireDone(data)
                    break
                  case 'error':
                    handlers.onError?.(new Error(data.error || '未知错误'))
                    break
                }
              } catch {
                /* 忽略单行解析错误 */
              }
              currentEvent = ''
            }
          }
        }
        // 连接正常关闭但未收到 done 事件：兜底结束，避免前端一直卡在“生成中”
        fireDone({})
      })
      .catch((error) => {
        if (error.name !== 'AbortError') {
          handlers.onError?.(error)
        }
      })

    return controller
  }

  return { connect }
}
