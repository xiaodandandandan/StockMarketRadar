<script setup lang="ts">
/**
 * 板块走势与资金卡片容器：A 股板块 → 分隔条 → 海外指数。
 *
 * 两组标的共用 SectorCard，差别只在卡片内部分流；
 * 分隔条用 join 到列表里的哨兵项实现，避免把卡片模板写两遍。
 */
import { computed } from 'vue'
import { SEC, SEC_A, SEC_G, store } from '@/lib/store'
import type { SectorItem } from '@/types/market'
import { fmt } from '@/lib/format'
import { useGlobalSignal } from '@/composables/useGlobalSignal'
import SectorCard from './SectorCard.vue'

type Cell = SectorItem | { sep: true }

const { pool, verdict, ovDim } = useGlobalSignal()

const file = computed(() => store.sectors)
const boards = computed(() => SEC_A.value)
const globs = computed(() => SEC_G.value)

const cells = computed<Cell[]>(() => {
  const out: Cell[] = [...boards.value]
  if (globs.value.length) out.push({ sep: true })
  out.push(...globs.value)
  return out
})

const sub = computed(() =>
  file.value
    ? `${file.value.trade_date} 收盘 · ${boards.value.length} 个板块/期货` +
      (globs.value.length ? ` · ${globs.value.length} 个海外指数` : '')
    : '未采集',
)

const firstFlowKind = computed(() => boards.value[0]?.flow?.kind)
const pctColor = (v: number): string => (v > 0.001 ? 'var(--up)' : v < -0.001 ? 'var(--down)' : 'var(--dim)')
</script>

<template>
  <div class="card mt16">
    <div class="card-h">
      <h3>板块走势与资金</h3>
      <span class="sub">{{ sub }}</span>
    </div>

    <!-- 全球联动判定带 -->
    <div v-if="pool.length >= 4" class="gk">
      <span class="gk-t">全球联动</span>
      <span
        v-for="c in pool"
        :key="c.name"
        class="gk-chip"
        :class="{ ov: c.overseas }"
        :title="c.overseas ? '海外指数' : 'A 股指数'"
      >
        {{ c.name }}<i class="v" :style="{ color: pctColor(c.pct) }">{{ c.pct > 0 ? '+' : '' }}{{ c.pct.toFixed(2) }}%</i>
      </span>
      <span class="gk-verdict" :class="verdict.cls">{{ verdict.text }}</span>
      <span v-if="ovDim" class="gk-ov" :title="ovDim.text">
        评分·外围 <b>{{ fmt(ovDim.score, 1) }}</b>/{{ ovDim.max }}
      </span>
    </div>

    <div v-if="!SEC.length" class="comm-warn">
      还没有板块数据，先跑一次：<br /><br />
      <code style="font-family: ui-monospace, monospace">python scripts/sectors.py</code>
    </div>

    <div v-else class="sec-grid">
      <template v-for="(c, i) in cells" :key="'sep' in c ? `sep-${i}` : c.code">
        <div v-if="'sep' in c" class="sec-sep">
          <b>海外指数</b>
          <span>与 A 股同一套缠论口径　无境内主力资金概念</span>
        </div>
        <SectorCard v-else :item="c" />
      </template>
    </div>

    <div v-if="SEC.length" class="sec-foot">
      <b>口径</b>　{{ file?.note ?? '' }}
      <template v-if="firstFlowKind === 'board'">　资金为 <b>当日快照</b>，不是近 N 日累计。</template>
      　更新于 {{ file?.updated ?? '—' }}
    </div>
  </div>
</template>
