import { defineNuxtPlugin } from '#app'
import { Marked } from 'marked'
import hljs from 'highlight.js'

export default defineNuxtPlugin(() => {
  const marked = new Marked({
    gfm: true,
    breaks: true,
    highlight: function (code: string, lang: string) {
      if (lang && hljs.getLanguage(lang)) {
        try {
          return hljs.highlight(code, { language: lang }).value
        } catch {
          return code
        }
      }
      return code
    },
  })

  return {
    provide: {
      marked,
    },
  }
})
