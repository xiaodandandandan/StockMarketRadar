<script setup lang="ts">
/** 题材热度（同花顺强势股归因）+ 全市场成交额近 60 日 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { M, THEMES, store } from '@/lib/store'
import { drawAmount } from '@/lib/chart'

const cv = ref<HTMLCanvasElement | null>(null)
const hist = computed(() => M.value.amount_history ?? [])
const avg20 = computed(() => M.value.avg20 ?? 0)
/** 东财取数失败时量能退化为成交量口径，标题跟着改，别拿成交量冒充金额 */
const isAmount = computed(() => (M.value.unit ?? 'amount') === 'amount')
const title = computed(() => (isAmount.value ? '两市成交额' : '两市成交量'))
const sub = computed(() => (isAmount.value ? '近60日' : '近60日 · 金额口径降级'))

function draw(): void {
  if (cv.value) drawAmount(cv.value, hist.value, avg20.value)
}

onMounted(() => nextTick(draw))
watch([hist, avg20, () => store.theme], () => nextTick(draw))

// 卡片宽度随窗口变化，柱状图需要按新宽度重排
let raf = 0
function onResize(): void {
  cancelAnimationFrame(raf)
  raf = requestAnimationFrame(draw)
}
onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  cancelAnimationFrame(raf)
})
</script>

<template>
  <div class="card">
    <div class="card-h"><h3>题材热度</h3><span class="sub">同花顺强势股归因</span></div>
    <div class="tags">
      <span v-for="t in THEMES" :key="t.tag" class="t">{{ t.tag }}<b>{{ t.n }}</b></span>
    </div>

    <div class="card-h" style="border-top: 1px solid var(--line)">
      <h3>{{ title }}</h3><span class="sub">{{ sub }}</span>
    </div>
    <div style="padding: 8px 10px 12px">
      <canvas ref="cv" style="width: 100%; height: 96px; display: block"></canvas>
    </div>
  </div>
</template>
