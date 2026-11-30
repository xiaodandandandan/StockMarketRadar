<script setup lang="ts">
/**
 * 结构读数 + 历史信号复盘。
 *
 * 读数与上方 K 线同源（都来自 indices[]），但用途相反：K 线看形态，
 * 这里给「最后中枢 / 最后笔 / MACD 柱」的可对账数字。
 */
import { computed } from 'vue'
import { curIndex } from '@/lib/store'
import { cls, fmt, pctTxt } from '@/lib/format'

interface Row {
  l: string
  v: string
  c?: string
  small?: boolean
  tag?: string
  sub?: string
}

const POS_CN: Record<string, string> = {
  above: '中枢上方（三买/突破区）',
  inside: '中枢区间内（震荡）',
  below: '中枢下方（弱势）',
}

const x = computed(() => curIndex.value)

const rows = computed<Row[]>(() => {
  const v = x.value
  if (!v) return []
  const out: Row[] = [
    { l: '现价', v: fmt(v.price, 2) },
    { l: '当日涨跌', v: pctTxt(v.pct), c: cls(v.pct) },
    { l: '最后中枢 ZG', v: fmt(v.zg, 2) },
    { l: '最后中枢 ZD', v: fmt(v.zd, 2) },
    { l: '位置判定', v: POS_CN[v.pos] ?? '—', small: true },
    {
      l: '最后笔方向',
      v: v.bi_dir === 'up' ? '向上笔' : v.bi_dir === 'down' ? '向下笔' : '—',
      c: v.bi_dir === 'up' ? 'up' : v.bi_dir === 'down' ? 'down' : undefined,
    },
    {
      l: 'MACD 柱',
      v: v.macd == null ? '—' : `${v.macd > 0 ? '+' : ''}${fmt(v.macd, 2)}`,
      c: v.macd == null ? undefined : v.macd > 0 ? 'up' : 'down',
    },
    { l: '近20日', v: pctTxt(v.ret20), c: cls(v.ret20) },
    { l: '近60日', v: pctTxt(v.ret60), c: cls(v.ret60) },
    { l: '量能比(5/20)', v: fmt(v.vol_ratio, 2) },
  ]
  out.push(
    v.sig
      ? { l: '当前信号', v: '', tag: v.sig.type, sub: v.sig.date }
      : { l: '当前信号', v: '', tag: '无', sub: '' },
  )
  return out
})

const hist = computed(() => x.value?.hist ?? [])
</script>

<template>
  <div class="card">
    <div class="card-h">
      <h3>结构读数</h3>
      <span class="sub">{{ x?.name ?? '—' }}</span>
    </div>
    <div class="side-stat">
      <div v-for="r in rows" :key="r.l" class="srow">
        <span class="l">{{ r.l }}</span>
        <span class="r num">
          <template v-if="r.tag">
            <span class="tag" :class="r.tag === '无' ? 'neu' : 'gold'">{{ r.tag }}</span>
            <span v-if="r.sub" style="color: var(--dim); font-size: 10px"> {{ r.sub }}</span>
          </template>
          <span v-else :class="r.c" :style="r.small ? 'font-size:11px' : undefined">{{ r.v }}</span>
        </span>
      </div>
    </div>

    <div class="card-h" style="border-top: 1px solid var(--line)">
      <h3>历史信号复盘</h3>
      <span class="sub">切片复算</span>
    </div>
    <div>
      <template v-if="hist.length">
        <div v-for="(h, i) in hist" :key="`${h.date}-${i}`" class="hist-item">
          <div class="h1">
            <span>{{ h.type }}</span>
            <span style="color: var(--dim); font-size: 10px">{{ h.date }}</span>
          </div>
          <div class="h2">
            {{ h.alive > 0 ? `连续 ${h.alive} 根仍成立` : '单次报出' }}　{{
              h.stop ? `结构位 ${fmt(h.stop, 2)}` : ''
            }}
          </div>
        </div>
      </template>
      <div v-else style="padding: 14px; color: var(--dim); font-size: 11.5px">
        近一年未复算出买点信号段
      </div>
    </div>
  </div>
</template>
