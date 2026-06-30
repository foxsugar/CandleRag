import { defineConfig, presetUno, presetAttributify, presetIcons } from 'unocss'

export default defineConfig({
  presets: [
    presetUno(),
    presetAttributify(),
    presetIcons(),
  ],
  shortcuts: {
    'flex-center': 'flex items-center justify-center',
    'flex-between': 'flex items-center justify-between',
    'card': 'bg-white rounded-lg shadow-sm border border-gray-100',
    'page-container': 'p-6 max-w-1400px mx-auto',
  },
  rules: [
    ['h-screen-minus-header', { height: 'calc(100vh - 60px)' }],
  ],
})
