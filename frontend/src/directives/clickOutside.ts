import type { Directive, DirectiveBinding } from 'vue'

// v-click-outside="handler" —— 点击元素外部时触发
export const clickOutside: Directive = {
  mounted(el: HTMLElement, binding: DirectiveBinding) {
    ;(el as any).__clickOutside__ = (event: MouseEvent) => {
      if (!(el === event.target || el.contains(event.target as Node))) {
        binding.value(event)
      }
    }
    document.addEventListener('click', (el as any).__clickOutside__)
  },
  unmounted(el: HTMLElement) {
    document.removeEventListener('click', (el as any).__clickOutside__)
  },
}
