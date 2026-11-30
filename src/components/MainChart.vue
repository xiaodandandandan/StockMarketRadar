<script setup lang="ts">
/**
 * 主图：标的切换 + 缠论 K 线 + 视窗条 + 图层开关。
 *
 * 视窗状态存在 store 里（按 code 独立），所以主图与弹窗共享同一个「看到哪一段」；
 * 视窗条的按钮改完视窗后 bumpVp()，所有 canvas 自己重绘。
 */
import { computed } from 'vue'
import {
  bumpVp,
  curIndex,
  datesOf,
  IDX,
  openModal,
  packOf,
  panBy,
  resetVp,
  selectCode,
  store,
  vpOf,
  vpTick,
  zoomBy,
  type LayerKey,
} from '@/lib/store'
import { fmt, shortName } from '@/lib/format'
import ChanChart from './ChanChart.vue'

const x = computed(() => curIndex.value)
const code = computed(() => store.curCode)

const LAYERS: { k: LayerKey; t: string }[] = [
  { k: 'bi', t: '笔' },
  { k: 'zs', t: '中枢' },
  { k: 'ma', t: '均线' },
  { k: 'vol', t: '成交量' },
  { k: 'macd', t: 'MACD' },
  { k: 'fx', t: '分型' },
]

/** 视窗区间文案：起止日期 + 第几根到第几根 / 总共几根 */
const vpInfo = computed(() => {
  // 依赖 vpTick，拖拽/缩放后自动重算
  void vpTick.value
  const c = code.value
  const v = vpOf(c)
  const d = packOf(c)
  if (!v || !d) return { head: '—', cnt: '' }
  const dates = datesOf(c)
  const s0 = Math.max(0, v.end - v.span + 1)
  return {
    head: `${dates[s0] ?? ''} → ${dates[v.end] ?? ''}`,
    cnt: `${s0 + 1}–${v.end + 1} / ${d.n} 根`,
  }
})

function act(a: string): void {
  const c = code.value
  const v = vpOf(c)
  if (!v) return
  if (a === 'left') panBy(c, -Math.max(2, Math.round(v.span * 0.4)))
  else if (a === 'right') panBy(c, Math.max(2, Math.round(v.span * 0.4)))
  else if (a === 'zin') zoomBy(c, 0.82, null)
  else if (a === 'zout') zoomBy(c, 1.22, null)
  else if (a === 'reset') resetVp(c)
  else if (a === 'expand') openModal(c)
  bumpVp()
}
</script>

<template>
  <div class="card">
    <div class="card-h">
      <h3>{{ x ? `${x.name} · 日线缠论结构` : '指数结构' }}</h3>
      <span class="sub">
        <template v-if="x">
          中枢 [{{ fmt(x.zd, 2) }}, {{ fmt(x.zg, 2) }}]　共 {{ x.zs_count }} 个中枢 /
          {{ x.bi_count }} 个笔端点
        </template>
        <template v-else>笔 / 中枢 / 量能 / MACD</template>
      </span>
    </div>

    <div class="chart-tabs">
      <button
        v-for="i in IDX"
        :key="i.code"
        :class="{ on: i.code === code }"
        @click="selectCode(i.code)"
      >
        {{ shortName(i.name) }}
      </button>
    </div>

    <div class="chart-wrap">
      <ChanChart :code="code" @pick="openModal(code)" />
    </div>

    <div class="vp-bar">
      <span>
        <b style="color: var(--muted); font-weight: 500">{{ vpInfo.head }}</b>
        　{{ vpInfo.cnt }}
      </span>
      <div class="vp-btns">
        <button title="左移" @click="act('left')">◀</button>
        <button title="右移" @click="act('right')">▶</button>
        <button title="放大（缩短区间）" @click="act('zin')">＋</button>
        <button title="缩小（拉长区间）" @click="act('zout')">－</button>
        <button title="显示全部 K 线" @click="act('reset')">全览</button>
        <button class="acc" title="弹窗放大" @click="act('expand')">⤢ 放大</button>
      </div>
    </div>

    <div class="layer">
      <label v-for="l in LAYERS" :key="l.k">
        <input v-model="store.layers[l.k]" type="checkbox" />
        <span>{{ l.t }}</span>
      </label>
    </div>
  </div>
</template>
