<script setup lang="ts">
/**
 * 单个板块 / 期货 / 海外指数卡。
 *
 * 底部「资金」按口径分流，这是三种标的最实质的差异，所以放在这里而不是父组件：
 *   行业板块 → 当日主力净额（净额 ÷ 流入做强度，避免条子一律满格）
 *   期货     → 持仓量与日变化
 *   海外指数 → 无境内资金概念，改区间表现 + 连续涨跌
 */
import { computed } from 'vue'
import type { SectorItem } from '@/types/market'
import { openModal } from '@/lib/store'
import { cls, fmt, pctTxt } from '@/lib/format'
import ChanChart from './ChanChart.vue'
import PosTag from './PosTag.vue'

const props = defineProps<{ item: SectorItem }>()

const f = computed(() => props.item.flow ?? null)
const isGlobal = computed(() => props.item.group === 'global' || props.item.kind === '指数')

const pctColor = (v: number | undefined): string =>
  (v ?? 0) > 0 ? 'var(--up)' : (v ?? 0) < 0 ? 'var(--down)' : 'var(--dim)'

/** 区间表现条的宽度：±15% 满格 */
const perfWidth = computed(() =>
  Math.max(3, Math.min(100, (Math.abs(props.item.ret20 || 0) / 15) * 100)).toFixed(1),
)

/** 净额强度 = 净额 ÷ 流入 */
const strength = computed(() => {
  const net = f.value?.net ?? 0
  const inflow = f.value?.inflow ?? 0
  return Math.min(100, (Math.abs(net) / (inflow || 1)) * 100)
})

/** 持仓变化条：相对上一日持仓的比例 */
const holdWidth = computed(() => {
  const chg = f.value?.hold_chg ?? 0
  const prev = Math.max(1, f.value?.hold_prev ?? 1)
  return Math.min(100, (Math.abs(chg) / prev) * 100).toFixed(1)
})

const streakText = computed(() => {
  const s = props.item.streak || 0
  return s ? `${Math.abs(s)} 连${s > 0 ? '涨' : '跌'}` : '平盘'
})
</script>

<template>
  <div
    class="sec"
    :data-code="item.code"
    :title="`点击放大 ${item.name} 日线`"
    @click="openModal(item.code)"
  >
    <div class="sec-h">
      <span class="nm">{{ item.name }}</span>
      <PosTag :pos="item.pos" />
      <span v-if="item.market" class="tag neu" style="font-size: 9px">{{ item.market }}</span>
      <span v-if="item.sig" style="margin-left: auto">
        <span class="tag gold">{{ item.sig.type }}</span>
      </span>
      <span class="px num">{{ fmt(item.price, 2) }}</span>
      <span class="pc num" :class="cls(item.pct)">{{ pctTxt(item.pct) }}</span>
    </div>

    <ChanChart :code="item.code" mini :clickable="false" />

    <div class="sec-meta">
      <div><b>ZG</b><span class="num">{{ fmt(item.zg, 2) }}</span></div>
      <div><b>ZD</b><span class="num">{{ fmt(item.zd, 2) }}</span></div>
      <div>
        <b>最后笔</b>
        <span>{{ item.bi_dir === 'up' ? '向上' : item.bi_dir === 'down' ? '向下' : '—' }}</span>
      </div>
      <div>
        <b>近20日</b><span class="num" :class="cls(item.ret20)">{{ pctTxt(item.ret20) }}</span>
      </div>
    </div>

    <div class="sec-flow">
      <!-- 海外指数：区间表现 -->
      <template v-if="isGlobal">
        <div class="fl-h">
          <span>近 20 日</span>
          <b class="num" :style="{ color: pctColor(item.ret20) }">{{ pctTxt(item.ret20) }}</b>
        </div>
        <div class="fl-bar">
          <i :style="{ width: `${perfWidth}%`, background: pctColor(item.ret20) }"></i>
        </div>
        <div class="fl-d">
          近 5 日 {{ pctTxt(item.ret5) }} · {{ streakText }} · 近 60 日 {{ pctTxt(item.ret60) }}
        </div>
      </template>

      <!-- 无资金数据 -->
      <template v-else-if="!f">
        <div class="fl-h"><span>资金</span><b style="color: var(--dim)">未取到</b></div>
      </template>

      <!-- 期货：持仓量 -->
      <template v-else-if="f.kind === 'futures'">
        <div class="fl-h">
          <span>持仓</span>
          <b class="num">
            {{ fmt(f.hold, 0) }} 手
            <span :style="{ color: pctColor(f.hold_chg) }">
              ({{ (f.hold_chg ?? 0) > 0 ? '+' : '' }}{{ fmt(f.hold_chg, 0) }})
            </span>
          </b>
        </div>
        <div class="fl-bar">
          <i :style="{ width: `${holdWidth}%`, background: pctColor(f.hold_chg) }"></i>
        </div>
        <div class="fl-d">
          估算成交额 {{ fmt(f.amount, 1) }} 亿 · 持仓金额 {{ fmt(f.hold_amount, 0) }} 亿
        </div>
      </template>

      <!-- 行业板块：主力净额 -->
      <template v-else>
        <div class="fl-h">
          <span>主力净额</span>
          <b class="num" :style="{ color: pctColor(f.net) }">
            {{ (f.net ?? 0) > 0 ? '+' : '' }}{{ fmt(f.net, 2) }} 亿
          </b>
        </div>
        <div class="fl-bar">
          <i :style="{ width: `${Math.max(3, strength).toFixed(1)}%`, background: pctColor(f.net) }"></i>
        </div>
        <div class="fl-d">
          流入 {{ fmt(f.inflow, 1) }} 亿 · 流出 {{ fmt(f.outflow, 1) }} 亿 · 净额占流入
          {{ strength.toFixed(1) }}%<template v-if="f.lead">
            · 领涨 {{ f.lead }}{{ f.lead_pct != null ? ` ${pctTxt(f.lead_pct)}` : '' }}</template
          >
        </div>
      </template>
    </div>
  </div>
</template>
