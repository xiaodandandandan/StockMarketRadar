/**
 * 缠论 K 线绘制引擎 —— 纯 canvas，不依赖组件实例。
 *
 * 主图 / 弹窗 / 缩略图 / 板块小图共用同一份 drawChart：差别只在 opt.mini
 * （缩略图不画成交量、MACD、坐标轴，笔与中枢必画）。这样「图上看到的笔」
 * 与「判定买点用的笔」永远是同一套，不会出现图榜不一致。
 */
import { datesOf, packOf, panBy, resetVp, vpOf, zoomBy, type LayerKey } from '@/lib/store'
import { fmt, yi } from '@/lib/format'

/** 主题调色板：一次取全，按主题名缓存。
 *
 * 为什么不能直接用 getComputedStyle：它会强制样式重算，而 K 线循环里逐根取色
 * （90 根 × 2 次 × 9 张 canvas）会让拖拽每帧多做一千多次样式计算。
 * 主题只可能通过 dataset.theme 变，拿它当缓存键即可 —— 换主题时键变，自动重取。
 */
export interface Palette {
  line: string
  dim: string
  up: string
  down: string
  panel: string
  gold: string
  acc: string
}

let _pal: Palette | null = null
let _palTheme = ''

export function palette(): Palette {
  const theme = document.documentElement.dataset.theme ?? ''
  if (_pal && _palTheme === theme) return _pal
  const cs = getComputedStyle(document.documentElement)
  const get = (n: string): string => cs.getPropertyValue(n).trim()
  _pal = {
    line: get('--line'),
    dim: get('--dim'),
    up: get('--up'),
    down: get('--down'),
    panel: get('--panel'),
    gold: get('--gold'),
    acc: get('--acc'),
  }
  _palTheme = theme
  return _pal
}

/** 单变量取色（palette 里没有的变量才走实时查询）。主题切换后重绘即可自动跟随 */
export const cssv = (n: string): string => {
  const key = n.replace(/^--/, '')
  const p = palette() as unknown as Record<string, string>
  if (key in p) return p[key]
  return getComputedStyle(document.documentElement).getPropertyValue(n).trim()
}

const PRICE = 100 // 价格 ×100 打包

export interface ChartOpt {
  mini?: boolean
  layers?: Record<LayerKey, boolean>
}

export interface ChartCache {
  n: number
  s0: number
  s1: number
  cw: number
  pl: number
  code: string
  mini: boolean
}

/** canvas 上挂的绘制元信息，供指针交互换算「像素 → 第几根」 */
const CACHE = new WeakMap<HTMLCanvasElement, ChartCache>()

export const cacheOf = (cv: HTMLCanvasElement): ChartCache | undefined => CACHE.get(cv)

export function drawChart(cv: HTMLCanvasElement, code: string, opt: ChartOpt = {}): void {
  const mini = !!opt.mini
  const d = packOf(code)
  if (!d) return
  const DATES = datesOf(code)
  const W = cv.clientWidth
  const H = cv.clientHeight
  if (W < 24 || H < 24) return

  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  // 尺寸没变就不要重设 width：赋值会丢弃后备缓冲并触发一次重分配，
  // 拖拽时每帧都做纯属浪费。清屏交给下面的 clearRect。
  const pxW = Math.round(W * dpr)
  const pxH = Math.round(H * dpr)
  if (cv.width !== pxW || cv.height !== pxH) {
    cv.width = pxW
    cv.height = pxH
  }
  const g = cv.getContext('2d')
  if (!g) return
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, W, H)

  // 主题色一次性取全，后面全部走局部变量（见 palette 的说明）
  const P = palette()

  const n = d.n
  const vp = mini ? null : vpOf(code)
  const s1 = mini ? n - 1 : vp!.end
  const s0 = mini ? 0 : Math.max(0, s1 - vp!.span + 1)
  const cnt = s1 - s0 + 1

  const narrow = W < 620
  const big = !mini && W >= 900
  const PL = mini ? 6 : narrow ? 44 : 56
  const PR = mini ? 6 : narrow ? 40 : 50
  const PT = mini ? 8 : 14
  const PB = mini ? 6 : 20

  const L = opt.layers
  const hasVol = !mini && !!L?.vol
  const hasMacd = !mini && !!L?.macd
  const totH = H - PT - PB
  const g1 = hasVol ? 8 : 0
  const g2 = hasMacd ? 8 : 0
  const volH = hasVol ? totH * 0.15 : 0
  const macdH = hasMacd ? totH * 0.2 : 0
  const mainH = totH - volH - macdH - g1 - g2
  const mainTop = PT
  const mainBot = PT + mainH
  const volTop = mainBot + g1
  const volBot = volTop + volH
  const macdTop = volBot + g2

  const cw = (W - PL - PR) / cnt
  const X = (i: number): number => PL + (i - s0 + 0.5) * cw
  const cO = d.o
  const cH = d.h
  const cL = d.l
  const cC = d.c
  const cV = d.v
  const cM = d.md

  // ---- 价格区间：K 线高点低点 + 窗口内的笔端点，一起纳入
  let hi = -1e9
  let lo = 1e9
  for (let i = s0; i <= s1; i++) {
    if (cH[i] > hi) hi = cH[i]
    if (cL[i] < lo) lo = cL[i]
  }
  for (const p of d.bi ?? []) {
    if (p[0] < s0 || p[0] > s1) continue
    if (p[2] > hi) hi = p[2]
    if (p[2] < lo) lo = p[2]
  }
  if (!(hi > lo)) hi = lo + 1
  const pad = (hi - lo) * 0.08
  hi += pad
  lo -= pad
  const Y = (p: number): number => mainBot - ((p - lo) / (hi - lo)) * mainH

  // ---- 网格与左侧价格刻度
  if (!mini) {
    g.strokeStyle = P.line
    g.lineWidth = 1
    g.font = `${big ? 11 : narrow ? 9 : 10}px system-ui`
    g.textAlign = 'right'
    for (let gi = 0; gi <= 4; gi++) {
      const gy = mainTop + (mainH * gi) / 4
      g.beginPath()
      g.moveTo(PL, gy + 0.5)
      g.lineTo(W - PR, gy + 0.5)
      g.stroke()
      g.fillStyle = P.dim
      g.fillText(((hi - (hi - lo) * (gi / 4)) / PRICE).toFixed(2), PL - 6, gy + 3.5)
    }
  }

  g.save()
  g.beginPath()
  g.rect(PL - 1, PT - 1, W - PL - PR + 2, H - PB - PT + 2)
  g.clip()

  // ---- 中枢：最后一个高亮
  if (mini || L?.zs) {
    const zsAll = d.zs ?? []
    zsAll.forEach((z, zi) => {
      if (z[1] < s0 || z[0] > s1) return
      const a = Math.max(z[0], s0)
      const b = Math.min(z[1], s1)
      const x0 = X(a) - cw * 0.5
      const x1 = X(b) + cw * 0.5
      const y0 = Y(z[3])
      const y1 = Y(z[2])
      const isLast = zi === zsAll.length - 1
      g.fillStyle = mini
        ? isLast
          ? 'rgba(232,179,57,.18)'
          : 'rgba(120,140,170,.08)'
        : isLast
          ? 'rgba(232,179,57,.13)'
          : 'rgba(120,140,170,.045)'
      g.fillRect(x0, y0, Math.max(2, x1 - x0), Math.max(1, y1 - y0))
      g.strokeStyle = isLast ? 'rgba(232,179,57,.62)' : 'rgba(120,140,170,.26)'
      g.lineWidth = isLast ? 1.3 : 1
      g.strokeRect(x0 + 0.5, y0 + 0.5, Math.max(2, x1 - x0), Math.max(1, y1 - y0))
    })
  }

  // ---- 均线 MA5 / MA10 / MA20
  if (!mini && L?.ma) {
    const MAS: [number, string][] = [
      [5, '#e8b339'],
      [10, '#4a9eff'],
      [20, '#b07ad4'],
    ]
    for (const [per, col] of MAS) {
      g.beginPath()
      g.strokeStyle = col
      g.lineWidth = 1
      g.globalAlpha = 0.72
      let started = false
      for (let k = Math.max(s0, per - 1); k <= s1; k++) {
        let s = 0
        for (let q = k - per + 1; q <= k; q++) s += cC[q]
        const yv = Y(s / per)
        if (!started) {
          g.moveTo(X(k), yv)
          started = true
        } else g.lineTo(X(k), yv)
      }
      g.stroke()
      g.globalAlpha = 1
    }
  }

  // ---- K 线
  const bw = Math.max(1, Math.min(cw * 0.68, 11))
  for (let k = s0; k <= s1; k++) {
    const up = cC[k] >= cO[k]
    const col = up ? P.up : P.down
    g.strokeStyle = col
    g.fillStyle = col
    g.lineWidth = 1
    const xc = X(k)
    g.beginPath()
    g.moveTo(xc, Y(cH[k]))
    g.lineTo(xc, Y(cL[k]))
    g.stroke()
    const ya = Y(Math.max(cO[k], cC[k]))
    const yb = Y(Math.min(cO[k], cC[k]))
    g.fillRect(xc - bw / 2, ya, bw, Math.max(1, yb - ya))
  }

  // ---- 分型
  if (!mini && L?.fx) {
    for (const f of d.fx ?? []) {
      if (f[0] < s0 || f[0] > s1) continue
      const yv = Y(f[2])
      g.fillStyle = f[1] === 1 ? P.down : P.up
      g.beginPath()
      g.arc(X(f[0]), f[1] === 1 ? yv - 7 : yv + 7, 2, 0, Math.PI * 2)
      g.fill()
    }
  }

  // ---- 笔
  if (mini || L?.bi) {
    const bi = d.bi ?? []
    if (bi.length > 1) {
      g.beginPath()
      g.strokeStyle = mini ? 'rgba(74,158,255,.88)' : 'rgba(74,158,255,.78)'
      g.lineWidth = mini ? 1.5 : 1.4
      bi.forEach((p, j) => {
        if (j === 0) g.moveTo(X(p[0]), Y(p[2]))
        else g.lineTo(X(p[0]), Y(p[2]))
      })
      g.stroke()
      if (!mini) {
        for (const p of bi) {
          if (p[0] < s0 || p[0] > s1) continue
          g.beginPath()
          g.arc(X(p[0]), Y(p[2]), 2.2, 0, Math.PI * 2)
          g.fillStyle = 'rgba(74,158,255,.95)'
          g.fill()
        }
      } else {
        const last = bi[bi.length - 1]
        g.beginPath()
        g.arc(X(last[0]), Y(last[2]), 2.6, 0, Math.PI * 2)
        g.fillStyle = '#4a9eff'
        g.fill()
      }
    }
  }

  // ---- 中枢标签：放最上层，避免被 K 线压住
  if (!mini && L?.zs && !narrow) {
    const zAll = d.zs ?? []
    if (zAll.length) {
      const lz = zAll[zAll.length - 1]
      if (lz[1] >= s0 && lz[0] <= s1) {
        const za = Math.max(lz[0], s0)
        const lx0 = X(za) - cw * 0.5
        const ly0 = Y(lz[3])
        const ly1 = Y(lz[2])
        g.font = `${big ? 10.5 : 9}px system-ui`
        g.textAlign = 'left'
        const t1 = `ZG ${(lz[3] / PRICE).toFixed(2)}`
        const t2 = `ZD ${(lz[2] / PRICE).toFixed(2)}`
        const wMax = Math.max(g.measureText(t1).width, g.measureText(t2).width) + 8
        const bx = Math.min(Math.max(PL + 4, lx0 + 4), W - PR - wMax - 4)
        g.fillStyle = P.panel
        g.globalAlpha = 0.93
        g.fillRect(bx - 3, ly0 + 1, wMax, 23)
        g.globalAlpha = 1
        g.strokeStyle = 'rgba(232,179,57,.35)'
        g.lineWidth = 1
        g.strokeRect(bx - 2.5, ly0 + 1.5, wMax - 1, 22)
        g.fillStyle = 'rgba(232,179,57,1)'
        g.fillText(t1, bx, ly0 + 11)
        g.fillText(t2, bx, ly1 - 3)
      }
    }
  }

  // ---- 现价参考线
  if (!mini) {
    const yL0 = Y(cC[n - 1])
    if (yL0 > mainTop && yL0 < mainBot) {
      g.strokeStyle = P.dim
      g.globalAlpha = 0.5
      g.setLineDash([3, 3])
      g.lineWidth = 1
      g.beginPath()
      g.moveTo(PL, yL0 + 0.5)
      g.lineTo(W - PR, yL0 + 0.5)
      g.stroke()
      g.setLineDash([])
      g.globalAlpha = 1
    }
  }
  g.restore()

  // ---- 成交量
  if (hasVol) {
    g.save()
    g.beginPath()
    g.rect(PL - 1, volTop - 2, W - PL - PR + 2, volH + 4)
    g.clip()
    let vmax = 0
    for (let i = s0; i <= s1; i++) if (cV[i] > vmax) vmax = cV[i]
    if (!vmax) vmax = 1
    for (let i = s0; i <= s1; i++) {
      const bh = (cV[i] / vmax) * volH
      g.fillStyle = cC[i] >= cO[i] ? 'rgba(239,77,90,.55)' : 'rgba(22,185,121,.55)'
      g.fillRect(X(i) - bw / 2, volBot - bh, bw, bh)
    }
    g.restore()
    g.fillStyle = P.panel
    g.globalAlpha = 0.72
    g.fillRect(W - PR - 26, volTop + 1, 24, 11)
    g.globalAlpha = 1
    g.fillStyle = P.dim
    g.textAlign = 'left'
    g.font = `${big ? 10 : 9}px system-ui`
    g.fillText('VOL', W - PR - 24, volTop + 9)
  }

  // ---- MACD（含背驰两段面积标记）
  if (hasMacd && cM) {
    g.save()
    g.beginPath()
    g.rect(PL - 1, macdTop - 2, W - PL - PR + 2, macdH + 4)
    g.clip()
    let mMax = 1
    const mz = macdTop + macdH / 2
    for (let i = s0; i <= s1; i++) if (Math.abs(cM[i]) > mMax) mMax = Math.abs(cM[i])
    g.beginPath()
    g.moveTo(PL, mz + 0.5)
    g.lineTo(W - PR, mz + 0.5)
    g.strokeStyle = 'rgba(120,140,170,.28)'
    g.lineWidth = 1
    g.stroke()
    for (let i = s0; i <= s1; i++) {
      const bh = (Math.abs(cM[i]) / mMax) * (macdH / 2) * 0.94
      g.fillStyle = cM[i] >= 0 ? 'rgba(239,77,90,.68)' : 'rgba(22,185,121,.68)'
      g.fillRect(X(i) - bw / 2, cM[i] >= 0 ? mz - bh : mz, bw, Math.max(0.6, bh))
    }
    if (d.ar) {
      const marks: [number, number, string, string, string][] = [
        [d.ar[0][0], d.ar[0][1], 'rgba(74,158,255,.55)', 'rgba(74,158,255,.07)', 'A2 前段'],
        [d.ar[1][0], d.ar[1][1], 'rgba(232,179,57,.55)', 'rgba(232,179,57,.09)', 'A1 后段'],
      ]
      for (const [a0, a1, stroke, fill, label] of marks) {
        const s = Math.max(s0, a0)
        const e = Math.min(s1, a1)
        if (e < s0 || s > s1) continue
        const xa = X(s) - bw / 2
        const xb = X(e) - X(s) + bw
        g.fillStyle = fill
        g.fillRect(xa, macdTop + 1, xb, macdH - 2)
        g.strokeStyle = stroke
        g.lineWidth = 1
        g.setLineDash([2, 2])
        g.strokeRect(xa + 0.5, macdTop + 1.5, xb - 1, macdH - 3)
        g.setLineDash([])
        if (!narrow) {
          g.font = `${big ? 9.5 : 8}px system-ui`
          g.textAlign = 'center'
          g.fillStyle = stroke
          g.fillText(label, xa + xb / 2, macdTop + 9)
        }
      }
    }
    g.restore()
    g.fillStyle = P.panel
    g.globalAlpha = 0.72
    g.fillRect(W - PR - 32, macdTop + 1, 30, 11)
    g.globalAlpha = 1
    g.fillStyle = P.dim
    g.textAlign = 'left'
    g.font = `${big ? 10 : 9}px system-ui`
    g.fillText('MACD', W - PR - 30, macdTop + 9)
  }

  // ---- X 轴日期
  if (!mini) {
    g.fillStyle = P.dim
    g.textAlign = 'center'
    g.font = `${big ? 10 : narrow ? 8 : 9}px system-ui`
    const step = Math.max(1, Math.ceil(cnt / (narrow ? 4 : 8)))
    for (let i = s0; i <= s1; i += step) g.fillText(String(DATES[i] ?? '').slice(5), X(i), H - 6)
    if (DATES[s1]) {
      g.textAlign = 'right'
      g.fillText(String(DATES[s1]).slice(5), W - PR, H - 6)
    }
  }

  // ---- 右侧现价标签
  if (!mini) {
    const lc = cC[n - 1]
    const lUp = cC[n - 1] >= cO[n - 1]
    const yl = Math.max(mainTop + 7, Math.min(mainBot - 7, Y(lc)))
    const txt = (lc / PRICE).toFixed(2)
    g.font = `${big ? 11 : 10}px system-ui`
    g.textAlign = 'left'
    const tw = g.measureText(txt).width
    g.fillStyle = lUp ? P.up : P.down
    g.fillRect(W - PR + 2, yl - 8, Math.min(PR - 4, tw + 7), 16)
    g.fillStyle = '#fff'
    g.fillText(txt, W - PR + 5, yl + 3.5)
  }

  CACHE.set(cv, { n, s0, s1, cw, pl: PL, code, mini })
}

/* ------------------------------------------------------------------ 交互 */

export interface AttachOpt {
  mini?: boolean
  tipEl?: HTMLElement | null
  onPick?: () => void
  onRedraw?: () => void
}

/**
 * 绑定指针交互：拖拽平移、滚轮缩放、方向键、双击复位、单击放大。
 * 返回解绑函数 —— 组件卸载时必须调用，否则缩略图重建会重复绑定。
 */
export function attachChart(cv: HTMLCanvasElement, code: string, opt: AttachOpt = {}): () => void {
  const mini = !!opt.mini
  const tip = opt.tipEl ?? null
  let drag: { x: number; end: number; cw: number; moved: boolean } | null = null

  const redraw = (): void => opt.onRedraw?.()

  const showTip = (e: PointerEvent): void => {
    const cc = cacheOf(cv)
    if (!cc || mini || !tip) return
    const d = packOf(code)
    if (!d) return
    const rect = cv.getBoundingClientRect()
    const cx = e.clientX - rect.left
    const idx = cc.s0 + Math.floor((cx - cc.pl) / cc.cw)
    if (idx < cc.s0 || idx > cc.s1) {
      tip.style.display = 'none'
      return
    }
    const oo = d.o[idx] / PRICE
    const ccv = d.c[idx] / PRICE
    const hh = d.h[idx] / PRICE
    const ll = d.l[idx] / PRICE
    const pv = (ccv / oo - 1) * 100
    const color = pv >= 0 ? 'var(--up)' : 'var(--down)'
    tip.innerHTML =
      `<b>${datesOf(code)[idx] ?? ''}</b><br>` +
      `开 ${oo.toFixed(2)}　高 ${hh.toFixed(2)}<br>` +
      `低 ${ll.toFixed(2)}　收 ${ccv.toFixed(2)}<br>` +
      `<span style="color:${color}">${pv >= 0 ? '+' : ''}${pv.toFixed(2)}%</span>` +
      `<span style="color:var(--dim)">　量 ${yi(d.v[idx] * 100)}</span>`
    tip.style.display = 'block'
    const tw = tip.offsetWidth
    let lx = cx + 14
    if (lx + tw > cv.clientWidth - 4) lx = cx - tw - 14
    tip.style.left = `${Math.max(4, lx)}px`
    tip.style.top = `${Math.max(4, e.clientY - rect.top - 10)}px`
  }

  const onDown = (e: PointerEvent): void => {
    if (mini) {
      showTip(e)
      return
    }
    const v = vpOf(code)
    if (!v) return
    const cc = cacheOf(cv)
    drag = { x: e.clientX, end: v.end, cw: cc ? cc.cw : 1, moved: false }
    try {
      cv.setPointerCapture(e.pointerId)
    } catch {
      /* 某些环境不支持捕获，忽略即可 */
    }
    cv.style.cursor = 'grabbing'
  }

  const onMove = (e: PointerEvent): void => {
    if (drag) {
      const dx = e.clientX - drag.x
      if (Math.abs(dx) > 2) drag.moved = true
      const v = vpOf(code)
      const d = packOf(code)
      if (v && d) {
        const bars = Math.round(-dx / Math.max(drag.cw, 0.5))
        const ne = Math.max(v.span - 1, Math.min(d.n - 1, drag.end + bars))
        if (ne !== v.end) {
          v.end = ne
          redraw()
        }
      }
      return
    }
    showTip(e)
  }

  const onUp = (e: PointerEvent): void => {
    const wasDrag = !!drag?.moved
    drag = null
    cv.style.cursor = 'crosshair'
    try {
      cv.releasePointerCapture(e.pointerId)
    } catch {
      /* 同上 */
    }
    if (wasDrag) {
      redraw()
      return
    }
    if (!mini && opt.onPick) opt.onPick()
  }

  const onLeave = (): void => {
    if (tip) tip.style.display = 'none'
    if (!drag) cv.style.cursor = 'crosshair'
  }

  const onWheel = (e: WheelEvent): void => {
    if (mini) return
    const cc = cacheOf(cv)
    if (!cc) return
    e.preventDefault()
    const rect = cv.getBoundingClientRect()
    const anchor = cc.s0 + (e.clientX - rect.left - cc.pl) / cc.cw
    zoomBy(code, e.deltaY > 0 ? 1.16 : 0.86, anchor)
    redraw()
  }

  const onKey = (e: KeyboardEvent): void => {
    if (mini) return
    const v = vpOf(code)
    if (!v) return
    const k = e.key
    if (k === 'ArrowLeft') panBy(code, -Math.max(1, Math.round(v.span * 0.2)))
    else if (k === 'ArrowRight') panBy(code, Math.max(1, Math.round(v.span * 0.2)))
    else if (k === 'ArrowUp' || k === '+' || k === '=') zoomBy(code, 0.86, null)
    else if (k === 'ArrowDown' || k === '-' || k === '_') zoomBy(code, 1.16, null)
    else if (k === 'Home') resetVp(code)
    else return
    e.preventDefault()
    redraw()
  }

  const onDbl = (e: MouseEvent): void => {
    if (mini) return
    e.preventDefault()
    resetVp(code)
    redraw()
  }

  cv.addEventListener('pointerdown', onDown)
  cv.addEventListener('pointermove', onMove)
  cv.addEventListener('pointerup', onUp)
  cv.addEventListener('pointerleave', onLeave)
  cv.addEventListener('wheel', onWheel, { passive: false })
  cv.addEventListener('keydown', onKey)
  cv.addEventListener('dblclick', onDbl)

  return () => {
    cv.removeEventListener('pointerdown', onDown)
    cv.removeEventListener('pointermove', onMove)
    cv.removeEventListener('pointerup', onUp)
    cv.removeEventListener('pointerleave', onLeave)
    cv.removeEventListener('wheel', onWheel)
    cv.removeEventListener('keydown', onKey)
    cv.removeEventListener('dblclick', onDbl)
  }
}

/* ------------------------------------------------------------------ 仪表盘 */

/** 分数 → 颜色：与等级色带一致，图表与文字共用同一判断 */
export const scoreColor = (score: number): string =>
  score >= 72 ? cssv('--up') : score >= 55 ? cssv('--gold') : score >= 38 ? '#8b7ad4' : cssv('--down')

/** 入场条件满足度：半圆弧 + 刻度 + 端点 */
export function drawGauge(cv: HTMLCanvasElement, score: number): void {
  const g = cv.getContext('2d')
  if (!g) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const W = 230
  const H = 132
  cv.width = W * dpr
  cv.height = H * dpr
  cv.style.width = `${W}px`
  cv.style.height = `${H}px`
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, W, H)

  const cx = W / 2
  const cy = H - 16
  const r = 92
  const start = Math.PI
  const end = Math.PI * 2
  const t = Math.max(0, Math.min(1, (Number(score) || 0) / 100))

  const line = cssv('--line')
  const col = scoreColor(score)

  g.beginPath()
  g.arc(cx, cy, r, start, end)
  g.lineWidth = 11
  g.strokeStyle = line
  g.lineCap = 'round'
  g.stroke()

  for (let i = 0; i <= 10; i++) {
    const a = start + (end - start) * (i / 10)
    g.beginPath()
    g.moveTo(cx + Math.cos(a) * (r - 14), cy + Math.sin(a) * (r - 14))
    g.lineTo(cx + Math.cos(a) * (r - 9), cy + Math.sin(a) * (r - 9))
    g.strokeStyle = line
    g.lineWidth = 1.5
    g.stroke()
  }

  g.beginPath()
  g.arc(cx, cy, r, start, start + (end - start) * t)
  g.lineWidth = 11
  g.strokeStyle = col
  g.stroke()

  const ea = start + (end - start) * t
  const ex = cx + Math.cos(ea) * r
  const ey = cy + Math.sin(ea) * r
  g.beginPath()
  g.arc(ex, ey, 5.5, 0, Math.PI * 2)
  g.fillStyle = col
  g.fill()
  g.beginPath()
  g.arc(ex, ey, 2.2, 0, Math.PI * 2)
  g.fillStyle = cssv('--panel')
  g.fill()
}

/** 全市场成交额柱状图（近 60 日 + 20 日均额虚线） */
export function drawAmount(
  cv: HTMLCanvasElement,
  hist: { date: string; v: number }[],
  avg20: number,
): void {
  if (!hist.length) return
  const g = cv.getContext('2d')
  if (!g) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const W = cv.clientWidth
  const H = 96
  if (W < 24) return
  cv.width = W * dpr
  cv.height = H * dpr
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, W, H)

  const max = hist.reduce((m, x) => Math.max(m, x.v), 0) || 1
  const n = hist.length
  const cw = W / n
  hist.forEach((x, i) => {
    const bh = (x.v / max) * (H - 14)
    g.fillStyle = i === n - 1 ? cssv('--acc') : 'rgba(74,158,255,.34)'
    g.fillRect(i * cw + 0.6, H - 4 - bh, Math.max(1, cw - 1.4), bh)
  })
  if (avg20) {
    const y = H - 4 - (avg20 / max) * (H - 14)
    g.beginPath()
    g.moveTo(0, y + 0.5)
    g.lineTo(W, y + 0.5)
    g.strokeStyle = 'rgba(232,179,57,.65)'
    g.setLineDash([3, 3])
    g.lineWidth = 1
    g.stroke()
    g.setLineDash([])
  }
  g.fillStyle = cssv('--dim')
  g.font = '9px system-ui'
  g.textAlign = 'left'
  g.fillText(`峰值 ${fmt(max / 1e8, 0)}亿`, 4, 11)
}
