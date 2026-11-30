/**
 * 「重新扫描」：让 dev / preview 服务器代跑一遍采集脚本。
 *
 * 前端是静态页，自己跑不了 Python，所以走 vite 中间件的两个端点：
 *   POST /api/rescan        开始（运行中返回 409）
 *   GET  /api/rescan/status 轮询进度
 *
 * 纯静态托管（把 dist/ 丢给 nginx、python -m http.server）时这两个端点不存在，
 * fetch 会拿到 404 —— 此时退化成一句提示，不影响看数。
 */
import { reactive } from 'vue'
import { loadAll } from './store'

export interface RescanSnapshot {
  running: boolean
  step: string
  ok: boolean | null
  error: string
  startedAt: string
  endedAt: string
  tradeDate: string
  log: string[]
  /** 页头上的结果提示，成功后 8 秒自动消失（失败则常显，等人处理） */
  tip: string
}

export const rs = reactive<RescanSnapshot>({
  running: false,
  step: '',
  ok: null,
  error: '',
  startedAt: '',
  endedAt: '',
  tradeDate: '',
  log: [],
  tip: '',
})

let tipTimer: number | null = null
function setTip(text: string, autoClear = false): void {
  if (tipTimer !== null) {
    window.clearTimeout(tipTimer)
    tipTimer = null
  }
  rs.tip = text
  if (autoClear) {
    tipTimer = window.setTimeout(() => {
      if (!rs.running) rs.tip = ''
    }, 8000)
  }
}

const api = (p: string): string => `${import.meta.env.BASE_URL}${p}`.replace(/\/{2,}/g, '/')

let timer: number | null = null

const stopPoll = (): void => {
  if (timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
}

const apply = (s: Partial<RescanSnapshot>): void => {
  Object.assign(rs, s)
}

const poll = (): void => {
  stopPoll()
  timer = window.setInterval(async () => {
    try {
      const r = await fetch(api('api/rescan/status'), { cache: 'no-store' })
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const s = (await r.json()) as RescanSnapshot
      apply(s)
      if (s.running) {
        setTip(`扫描中 · ${s.step || '准备'}`)
      } else {
        stopPoll()
        // 数据文件已被重写，重新拉一遍；失败时保留旧图，只挂错误提示
        if (s.ok) {
          await loadAll()
          setTip(`数据已更新${s.tradeDate ? ` · 交易日 ${s.tradeDate}` : ''}`, true)
        } else {
          setTip(`重扫失败：${s.error}`)
        }
      }
    } catch (e) {
      stopPoll()
      rs.running = false
      rs.error = e instanceof Error ? e.message : String(e)
    }
  }, 900)
}

export async function startRescan(): Promise<void> {
  if (rs.running) return
  rs.running = true
  rs.step = '提交任务'
  rs.ok = null
  rs.error = ''
  setTip('扫描中 · 提交任务')
  try {
    const r = await fetch(api('api/rescan'), { method: 'POST' })
    if (!r.ok && r.status !== 409) {
      throw new Error(
        r.status === 404
          ? '当前不是 dev / preview 服务，重扫接口不可用（请用 npm run dev）'
          : `HTTP ${r.status}`,
      )
    }
    apply((await r.json()) as RescanSnapshot)
    poll()
  } catch (e) {
    rs.running = false
    rs.step = ''
    rs.error = e instanceof Error ? e.message : String(e)
    setTip(rs.error)
  }
}
