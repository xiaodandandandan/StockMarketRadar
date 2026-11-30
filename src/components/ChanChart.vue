<script setup lang="ts">
/**
 * 通用 K 线画布：主图、弹窗放大、缩略图、板块小图都用它。
 *
 * 尺寸完全交给 CSS（父容器多高就画多高），组件仅通过 ResizeObserver 感知变化后重绘，
 * 所以从弹窗隐藏 → 展开这种 0 高度的过渡也能正确出图。
 */
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { attachChart, drawChart } from '@/lib/chart'
import { store, vpTick } from '@/lib/store'

const props = withDefaults(
  defineProps<{
    code: string
    /** 缩略图：不画量能/MACD/坐标轴，笔与中枢必画 */
    mini?: boolean
    /** 弹窗内：使用弹窗专用尺寸类与提示框样式 */
    modal?: boolean
    /** 点击画布是否弹出大图；缩略图由外层 @click 处理 */
    clickable?: boolean
  }>(),
  { mini: false, modal: false, clickable: true },
)

const emit = defineEmits<{ pick: [] }>()

const cv = ref<HTMLCanvasElement | null>(null)
const tip = ref<HTMLDivElement | null>(null)
let detach: (() => void) | null = null
let ro: ResizeObserver | null = null
let raf = 0

function draw(): void {
  if (!cv.value) return
  drawChart(cv.value, props.code, props.mini ? { mini: true } : { layers: store.layers })
}

function schedule(): void {
  cancelAnimationFrame(raf)
  raf = requestAnimationFrame(draw)
}

function bind(): void {
  if (!cv.value) return
  detach?.()
  detach = attachChart(cv.value, props.code, {
    mini: props.mini,
    tipEl: props.mini ? null : tip.value,
    onPick: props.mini || !props.clickable ? undefined : () => emit('pick'),
    // 走 rAF 而不是直接 draw：pointermove 每秒可达上百次，
    // 同步重绘会把同一帧画很多遍；schedule 只保留最后一帧。
    onRedraw: schedule,
  })
  draw()
}

onMounted(() => {
  bind()
  if (cv.value && 'ResizeObserver' in window) {
    ro = new ResizeObserver(() => schedule())
    ro.observe(cv.value)
  }
  window.addEventListener('resize', schedule)
})

onBeforeUnmount(() => {
  detach?.()
  ro?.disconnect()
  window.removeEventListener('resize', schedule)
  cancelAnimationFrame(raf)
})

/** code 变了：交互闭包里捕获的是旧 code，必须重新绑定 */
watch(
  () => props.code,
  async () => {
    await nextTick()
    bind()
  },
)

// 视窗（拖拽/缩放/翻页）与主题变了要重绘；缩略图永远画全量，不必跟随
watch(vpTick, () => {
  if (!props.mini) schedule()
})

watch(
  () => store.theme,
  () => schedule(),
)

watch(
  () => store.layers,
  () => {
    if (!props.mini) schedule()
  },
  { deep: true },
)

defineExpose({ draw })
</script>

<template>
  <canvas
    v-if="mini"
    ref="cv"
    class="mini-cv"
    @click="emit('pick')"
  ></canvas>
  <template v-else>
    <canvas
      ref="cv"
      class="chan-cv"
      :class="modal ? 'modal-cv' : 'main-cv'"
      tabindex="0"
    ></canvas>
    <div ref="tip" class="chart-tip" :class="{ mtip: modal }"></div>
  </template>
</template>
