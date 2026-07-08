/**
 * SSE 流式连接封装
 * 用于与后端 SSE 聊天接口通信
 */
export function useSSE() {
  const decoder = new TextDecoder()

  function connect(
    url: string,
    body: Record<string, unknown>,
    handlers: {
      onThinking?: (data: any) => void
      onToolCall?: (data: any) => void
      onChunk?: (text: string) => void
      onDone?: (data: any) => void
      onError?: (error: Error) => void
    }
  ): AbortController {
    const controller = new AbortController()
    let currentEvent = ''

    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          const errorText = await response.text()
          throw new Error(`HTTP ${response.status}: ${errorText}`)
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
            if (line.startsWith('event: ')) {
              currentEvent = line.slice(7).trim()
            } else if (line.startsWith('data: ')) {
              const dataStr = line.slice(6)
              try {
                const data = JSON.parse(dataStr)
                switch (currentEvent) {
                  case 'thinking':
                    // Agent 模式下 data 是整个 thought 对象
                    handlers.onThinking?.(data)
                    break
                  case 'tool_call':
                    handlers.onToolCall?.(data)
                    break
                  case 'chunk':
                    handlers.onChunk?.(data.text || '')
                    break
                  case 'done':
                    handlers.onDone?.(data)
                    break
                  case 'error':
                    handlers.onError?.(new Error(data.error || '未知错误'))
                    break
                }
              } catch {
                // 忽略解析错误
              }
              currentEvent = ''
            }
          }
        }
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
