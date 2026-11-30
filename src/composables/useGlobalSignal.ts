/**
 * 全球联动判定：5 个 A 股指数 + 3 个海外指数放进同一集合数涨跌。
 *
 * 只在「全部下跌」时报弱势信号 —— 7 跌已是明显偏弱但仍属分化，
 * 全跌才代表没有一处资金愿意承接。
 */
import { computed } from 'vue'
import { IDX, OVERSEAS, S, SEC_G } from '@/lib/store'
import { shortName } from '@/lib/format'

export interface Chip {
  name: string
  pct: number
  overseas: boolean
}

export type VerdictCls = 'weak' | 'near' | 'soft' | 'ok' | ''

export function useGlobalSignal() {
  /** 海外以 data.overseas 为准（与「外围」评分同一份数据），缺失时退回板块卡片 */
  const overseas = computed(() => (OVERSEAS.value.length ? OVERSEAS.value : SEC_G.value))

  const pool = computed<Chip[]>(() => [
    ...IDX.value.map((x) => ({ name: shortName(x.name), pct: x.pct, overseas: false })),
    ...overseas.value.map((x) => ({ name: shortName(x.name), pct: x.pct, overseas: true })),
  ])

  const counts = computed(() => {
    let up = 0
    let down = 0
    let flat = 0
    for (const x of pool.value) {
      if (x.pct > 0.001) up++
      else if (x.pct < -0.001) down++
      else flat++
    }
    return { up, down, flat, n: pool.value.length }
  })

  const verdict = computed<{ text: string; cls: VerdictCls }>(() => {
    const { up, down, n } = counts.value
    if (n < 4) return { text: '', cls: '' }
    if (down === n) return { text: `▼ 全部 ${n} 个指数下跌 · 弱势信号`, cls: 'weak' }
    if (down === n - 1) return { text: `▼ ${n - 1}/${n} 下跌 · 明显偏弱`, cls: 'near' }
    if (down > n / 2) return { text: `${down}/${n} 下跌 · 偏弱`, cls: 'soft' }
    if (up === n) return { text: `▲ 全部 ${n} 个指数上涨 · 强势`, cls: 'ok' }
    return { text: `${down} 跌 / ${up} 涨 · 分化`, cls: '' }
  })

  /** 头部的弱势 pill 只在「全跌」时出现 */
  const weakOn = computed(() => verdict.value.cls === 'weak' && pool.value.length >= 4)

  /** 「外围」这一维在总分里的分量，用来核对联动结论与评分是否自洽 */
  const ovDim = computed(() => S.value?.dims.find((d) => d.key === '外围'))

  return { pool, counts, verdict, weakOn, ovDim }
}
