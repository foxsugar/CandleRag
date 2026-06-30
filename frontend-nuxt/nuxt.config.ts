// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2024-11-01',
  devtools: { enabled: true },

  modules: [
    '@element-plus/nuxt',
    '@unocss/nuxt',
    '@pinia/nuxt',
  ],

  css: [
    'element-plus/dist/index.css',
    'highlight.js/styles/github.css',
  ],

  runtimeConfig: {
    public: {
      apiBase: process.env.NUXT_PUBLIC_API_BASE || 'http://localhost:8000/api/v1',
    },
  },

  unocss: {
    uno: true,
    attributify: true,
    icons: true,
  },

  elementPlus: {
    icon: 'ElIcon',
    importStyle: 'scss',
  },

  app: {
    head: {
      title: 'RAG + Agent 智能问答系统',
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
      ],
    },
  },
})
