<script setup lang="ts">
/**
 * 弹窗放大：同一份视窗状态，所以主图与弹窗永远看同一段。
 *
 * 指数弹窗里切换标的会同时切换主图（selectCode）；板块弹窗只切自己的标的，
 * 不动主图 —— 主图只承载指数，两者不要互相污染。
 */
import { computed, onBeforeUnmount, onMounted } from 'vue'
import {
  closeModal,
  datesOf,
  IDX,
  metaOf,
  packOf,
  SEC,
  store,
  vpOf,
  vpTick,
} from '@/lib/store'
import { fmt, shortName } from '@/lib/format'
import ChanChart from './ChanChart.vue'

const code = computed(() => store.modalCode || store.curCode)
const meta = computed(() => metaOf(code.value))

/** 指数带中枢/笔端点计数，板块没有 —— 用 in 收窄而不是给类型加可选字段 */
const sub = computed(() => {
  const m = meta.value
  if (!m) return ''
  const base = `中枢 [${fmt(m.zd, 2)}, ${fmt(m.zg, 2)}]`
  return 'zs_count' in m ? `${base}　${m.zs_count} 个中枢 / ${m.bi_count} 个笔端点` : base
})
const inSectors = computed(() => SEC.value.some((x) => x.code === code.value))
const tabs = computed(() => (inSectors.value ? SEC.value : IDX.value))

function switchTo(c: string): void {
  store.modalCode = c
  // 指数之间切换时同步主图；板块不联动
  if (!inSectors.value) store.curCode = c
}

const vpInfo = computed(() => {
  void vpTick.value
  const c = code.value
  const v = vpOf(c)
  const d = packOf(c)
  if (!v || !d) return null
  const dates = datesOf(c)
  const s0 = Math.max(0, v.end - v.span + 1)
  return { from: dates[s0] ?? '', to: dates[v.end] ?? '', a: s0 + 1, b: v.end + 1, n: d.n }
})

function onKey(e: KeyboardEvent): void {
  if (e.key === 'Escape' && store.modalOpen) closeModal()
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div v-if="store.modalOpen" class="modal">
    <div class="modal-mask" @click="closeModal()"></div>
    <div class="modal-body">
      <div class="modal-h">
        <div>
          <h3>{{ meta ? `${meta.name} · 日线缠论结构` : '—' }}</h3>
          <div class="sub">{{ sub }}</div>
        </div>
        <div class="chart-tabs">
          <button
            v-for="i in tabs"
            :key="i.code"
            :class="{ on: i.code === code }"
            @click="switchTo(i.code)"
          >
            {{ shortName(i.name) }}
          </button>
        </div>
        <button class="modal-x" @click="closeModal()">✕</button>
      </div>

      <div class="mcanvas-wrap">
        <ChanChart :code="code" modal :clickable="false" />
      </div>

      <div class="modal-foot">
        <span v-if="vpInfo">
          {{ vpInfo.from }} → {{ vpInfo.to }}　{{ vpInfo.a }}–{{ vpInfo.b }} / {{ vpInfo.n }} 根
        </span>
        <span v-else>—</span>
        <span style="margin-left: auto">
          拖拽平移 · 滚轮缩放 · ← → 翻页 · 双击复位 · Esc 关闭
        </span>
      </div>
    </div>
  </div>
</template>
