/**
 * 全局状态：数据、主题、当前标的、图表视窗、图层开关、弹窗。
 *
 * 这里不用 Pinia —— 页面只有一棵组件树、没有跨页面共享，一个模块级 reactive
 * 就够；引入状态库反而多一层 provider 配置。
 */
import { computed, reactive, ref } from 'vue'
import type {
  IndexInfo,
  KPack,
  KlineSeries,
  MarketData,
  SectorItem,
  SectorsFile,
} from '@/types/market'

export type LayerKey = 'bi' | 'zs' | 'ma' | 'vol' | 'macd' | 'fx'

export interface Viewport {
  span: number
  end: number
}

export const MIN_SPAN = 18
export const DEF_SPAN = 90

interface Store {
  data: MarketData | null
  sectors: SectorsFile | null
  loading: boolean
  error: string
  theme: 'dark' | 'light'
  curCode: string
  modalCode: string
  modalOpen: boolean
  layers: Record<LayerKey, boolean>
}

export const store = reactive<Store>({
  data: null,
  sectors: null,
  loading: true,
  error: '',
  theme: 'dark',
  curCode: '',
  modalCode: '',
  modalOpen: false,
  layers: { bi: true, zs: true, ma: true, vol: true, macd: true, fx: false },
})

/**
 * 视窗表：code → {span,end}。
 * 存成普通 Map 而不是响应式对象：拖拽时每帧都会改它，走 proxy 会白白触发
 * 一堆 watcher；重绘由 vpTick 统一驱动。
 */
const VP = new Map<string, Viewport>()

/** 视窗变化计数器，图表组件 watch 它来重绘 */
export const vpTick = ref(0)
export const bumpVp = (): void => {
  vpTick.value++
}

/* ------------------------------------------------------------------ 派生数据 */

export const S = computed(() => store.data?.signal)
export const M = computed(() => store.data?.market ?? {})
export const IDX = computed<IndexInfo[]>(() => store.data?.indices ?? [])
export const LIM = computed(() => store.data?.limit ?? { zt: [], dt: [], zt_n: 0, dt_n: 0 })
export const THEMES = computed(() => store.data?.themes ?? [])
export const OVERSEAS = computed(() => store.data?.overseas ?? [])
export const SEC = computed<SectorItem[]>(() => store.sectors?.items ?? [])

/** 板块与海外指数分组（海外没有境内资金流口径，展示形态不同） */
export const SEC_A = computed(() => SEC.value.filter((x) => x.group !== 'global'))
export const SEC_G = computed(() => SEC.value.filter((x) => x.group === 'global'))

/** 图表数据源：指数 kline + 板块/期货/海外 kline 合并成一张表 */
export const KL = computed<Record<string, KlineSeries>>(() => {
  const out: Record<string, KlineSeries> = { ...(store.data?.kline ?? {}) }
  for (const it of SEC.value) {
    if (it.kline) out[it.code] = { name: it.name, pack: it.kline, dates: it.dates ?? [] }
  }
  return out
})

export const curIndex = computed<IndexInfo | undefined>(() =>
  IDX.value.find((x) => x.code === store.curCode),
)

/** 弹窗里的标的元信息：指数或板块都可能 */
export const metaOf = (code: string): IndexInfo | SectorItem | null => {
  const i = IDX.value.find((x) => x.code === code)
  if (i) return i
  const s = SEC.value.find((x) => x.code === code)
  return s ?? null
}

export const packOf = (code: string): KPack | undefined => KL.value[code]?.pack

/**
 * 日期序列，强制与 pack 的 n 对齐。
 * 后端已按 pack 截断，这里再兜一层：旧数据（dates 全量、pack 只留尾部）
 * 会让 dates[end] 整体前移，纳指那种 520 根的数据会显示成半年前的日期。
 */
export const datesOf = (code: string): string[] => {
  const s = KL.value[code]
  if (!s) return []
  const d = s.dates ?? []
  const n = s.pack?.n ?? d.length
  return d.length > n ? d.slice(-n) : d
}

/* ------------------------------------------------------------------ 视窗 */

/** 取视窗，顺带做一次越界收敛（数据换手或跨度变化后仍成立） */
export const vpOf = (code: string): Viewport | null => {
  const d = packOf(code)
  if (!d) return null
  let v = VP.get(code)
  if (!v) {
    v = { span: Math.min(DEF_SPAN, d.n), end: d.n - 1 }
    VP.set(code, v)
  }
  v.span = Math.round(Math.max(Math.min(MIN_SPAN, d.n), Math.min(d.n, v.span)))
  v.end = Math.round(Math.max(v.span - 1, Math.min(d.n - 1, v.end)))
  return v
}

export const resetVp = (code: string): void => {
  const d = packOf(code)
  if (!d) return
  VP.set(code, { span: d.n, end: d.n - 1 })
  bumpVp()
}

export const panBy = (code: string, bars: number): void => {
  const d = packOf(code)
  const v = vpOf(code)
  if (!d || !v) return
  v.end = Math.max(v.span - 1, Math.min(d.n - 1, v.end + bars))
  bumpVp()
}

/** 以 anchorIdx（可为小数）为不动点缩放 */
export const zoomBy = (code: string, factor: number, anchorIdx?: number | null): void => {
  const d = packOf(code)
  const v = vpOf(code)
  if (!d || !v) return
  const s0 = Math.max(0, v.end - v.span + 1)
  const cnt = v.end - s0 + 1
  const frac =
    anchorIdx === null || anchorIdx === undefined
      ? 0.5
      : Math.max(0, Math.min(1, (anchorIdx - s0) / cnt))
  const ns = Math.round(Math.max(Math.min(MIN_SPAN, d.n), Math.min(d.n, v.span * factor)))
  if (ns === v.span) return
  const anchor = s0 + frac * cnt
  v.span = ns
  v.end = Math.max(ns - 1, Math.min(d.n - 1, Math.round(anchor + (1 - frac) * ns - 1)))
  bumpVp()
}

/* ------------------------------------------------------------------ 选中 / 弹窗 */

export const selectCode = (code: string): void => {
  store.curCode = code
}

export const openModal = (code?: string): void => {
  store.modalCode = code ?? store.curCode
  store.modalOpen = true
  document.documentElement.style.overflow = 'hidden'
}

export const closeModal = (): void => {
  store.modalOpen = false
  document.documentElement.style.overflow = ''
}

/* ------------------------------------------------------------------ 主题 */

export const applyTheme = (t: 'dark' | 'light'): void => {
  store.theme = t
  document.documentElement.dataset.theme = t
  bumpVp() // 颜色变量变了，所有 canvas 要重画
}

export const toggleTheme = (): void => {
  applyTheme(store.theme === 'dark' ? 'light' : 'dark')
}

/* ------------------------------------------------------------------ 加载 */

const withBase = (p: string): string => `${import.meta.env.BASE_URL}${p}`.replace(/\/{2,}/g, '/')

/**
 * 单文件版：scripts/bundle_html.py 会把两份 JSON 以 <script> 内联进 HTML。
 * file:// 下 fetch 会被 CORS 拦掉，所以内联优先，命中就不发请求。
 */
interface Inlined {
  __MB_DATA__?: MarketData
  __MB_SECTORS__?: SectorsFile
}

const inline = window as unknown as Inlined

export const loadAll = async (): Promise<void> => {
  store.loading = true
  store.error = ''
  try {
    if (inline.__MB_DATA__) {
      store.data = inline.__MB_DATA__
      store.sectors = inline.__MB_SECTORS__ ?? null
      if (store.data.indices.length) store.curCode = store.data.indices[0].code
      store.loading = false
      return
    }

    const [mdRes, secRes] = await Promise.all([
      fetch(withBase('data.json')),
      fetch(withBase('sectors.json')),
    ])
    if (!mdRes.ok) throw new Error(`data.json ${mdRes.status}`)
    const md = (await mdRes.json()) as MarketData
    // sectors.json 允许缺失：页面会退化成「只有指数」的形态并给出提示
    const sec = secRes.ok ? ((await secRes.json()) as SectorsFile) : null

    store.data = md
    store.sectors = sec
    if (md.indices.length) store.curCode = md.indices[0].code
    store.loading = false
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    store.loading = false
  }
}
