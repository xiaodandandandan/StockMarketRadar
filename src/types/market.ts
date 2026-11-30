/**
 * 数据契约 —— 与 scripts/collect.py、scripts/sectors.py 输出的 JSON 一一对应。
 *
 * 这里刻意不做「宽松兜底类型」：字段名一旦在 Python 侧改名，vue-tsc 会直接报错，
 * 而不是在页面上静默渲染成 "—"。
 */

/** 中枢位置：中枢上 / 中枢内 / 中枢下 */
export type CenPos = 'above' | 'inside' | 'below'
export type BiDir = 'up' | 'down'
export type SignalType = '一类买点' | '二类买点' | '三类买点' | '中枢突破'

export interface SignalTag {
  type: SignalType
  date: string
}

/**
 * 列式 K 线包（scripts/chanlun_core.py: pack）
 * 价格 ×100、MACD ×1000 取整，绘制时统一除以常量。
 */
export interface KPack {
  d0: string
  n: number
  o: number[]
  h: number[]
  l: number[]
  c: number[]
  v: number[]
  md?: number[]
  /** [index, 1=顶/0=底, price×100] */
  fx?: [number, number, number][]
  /** [index, 1=顶/0=底, price×100] */
  bi?: [number, number, number][]
  /** [start, end, ZD×100, ZG×100] */
  zs?: [number, number, number, number][]
  /** 背驰对比的两段 MACD 面积区间，[[A2start,A2end],[A1start,A1end]] */
  ar?: [[number, number], [number, number]]
}

export interface KlineSeries {
  name: string
  pack: KPack
  dates: string[]
}

export interface Dim {
  key: string
  score: number
  max: number
  text: string
}

export interface CheckItem {
  k: string
  ok: boolean
  now: string
  need: string
}

export interface OverseasScore {
  n: number
  down: number
  up: number
  all_down: boolean
  global_down: boolean
  score: number
  max: number
}

export interface Signal {
  score: number
  level: string
  /** 仓位姿态：可入场 / 观察 / 空仓 */
  posture: string
  text: string
  dims: Dim[]
  struct_ratio: number
  checks: CheckItem[]
  passed: number
  check_total: number
  overseas: OverseasScore
}

export interface HistSignal {
  type: SignalType
  date: string
  /** 连续多少根仍成立；0 表示单次报出 */
  alive: number
  stop?: number
}

export interface IndexInfo {
  code: string
  name: string
  price: number
  pct: number
  pos: CenPos
  zg: number
  zd: number
  bi_dir: BiDir | ''
  sig: SignalTag | null
  ret20: number
  ret60: number
  vol_ratio: number
  zs_count: number
  bi_count: number
  macd?: number
  hist?: HistSignal[]
  /** 回测用：评分结构比；页面不直接展示 */
  [extra: string]: unknown
}

export interface OverseasItem {
  key: string
  name: string
  code: string
  price: number
  pct: number
  pos: CenPos
  market: string
  date: string
  ret20: number
  zg: number
  zd: number
}

export interface AmountPoint {
  date: string
  v: number
}

export interface Market {
  amount?: number
  amount_history?: AmountPoint[]
  vol_ratio?: number
  avg20?: number
  pct?: number
  /** 'amount' = 金额（元）；'volume' = 成交量（手），东财取数失败时的降级口径 */
  unit?: 'amount' | 'volume'
}

export interface LimitStock {
  name: string
  lb: number
  reason?: string
  code?: string
}

export interface LimitPool {
  zt: LimitStock[]
  dt: LimitStock[]
  zt_n: number
  dt_n: number
}

export interface ThemeTag {
  tag: string
  n: number
}

export interface HotStock {
  name: string
  code: string
  pct: number
  tags: string[]
}

export interface Meta {
  generated: string
  trade_date: string
  source: string
}

export interface MarketData {
  meta: Meta
  signal: Signal
  market: Market
  overseas: OverseasItem[]
  indices: IndexInfo[]
  kline: Record<string, KlineSeries>
  limit: LimitPool
  themes: ThemeTag[]
  hot: HotStock[]
}

/** 板块 / 期货 / 海外指数：资金流三种形态 */
export interface BoardFlow {
  kind: 'board' | 'futures'
  inflow?: number
  outflow?: number
  net?: number
  lead?: string
  lead_pct?: number
  hold?: number
  hold_prev?: number
  hold_chg?: number
  hold_amount?: number
  amount?: number
}

export interface SectorItem {
  code: string
  /** 短名（bank / nasdaq / oil），`?open=` 用它比记代码方便 */
  key?: string
  name: string
  /** 'global' 表示海外指数，与 A 股板块分两组展示 */
  group?: 'a' | 'global'
  kind: string
  market?: string
  price: number
  pct: number
  pos: CenPos
  zg: number
  zd: number
  bi_dir: BiDir | ''
  sig: SignalTag | null
  ret5: number
  ret20: number
  ret60: number
  streak: number
  flow?: BoardFlow | null
  kline: KPack
  dates: string[]
}

export interface SectorsFile {
  trade_date: string
  updated: string
  note: string
  items: SectorItem[]
}
