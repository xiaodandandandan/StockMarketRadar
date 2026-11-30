/**
 * 无头自检探针：只在带 ?probe=N 时动态加载，不进首页包。
 *
 * 存在理由：这个页面的正确性很难靠肉眼看 —— 9 张 canvas、5 张缩略图，
 * 漏画一张不细看根本发现不了。改完样式或组件后跑一遍：
 *
 *   probe=1  渲染计数（区块数量、canvas 尺寸、横向溢出、JS 错误）
 *   probe=3  视窗接口（平移 / 缩放 / 全览 / 弹窗）
 *   probe=4  真实指针事件（点击弹窗、拖拽平移、滚轮缩放、方向键）
 *   probe=5  板块卡与联动判定
 *   probe=6  重新扫描按钮（触发后端采集中间件，只验提交与轮询是否接通）
 */
import { nextTick } from 'vue'
import { cacheOf, drawChart } from '@/lib/chart'
import { closeModal, openModal, panBy, resetVp, SEC, store, vpOf, zoomBy } from '@/lib/store'

const out: unknown[] = []
const put = (o: unknown): void => {
  out.push(o)
}

const q = <T extends Element = Element>(s: string): T | null => document.querySelector<T>(s)
const qa = (s: string): NodeListOf<Element> => document.querySelectorAll(s)
/** 等一帧：重绘现在走 rAF 合并，断言画面状态前必须先让这一帧落地 */
const frame = (): Promise<void> => new Promise((r) => requestAnimationFrame(() => r()))

function probe1(): void {
  const cv = q<HTMLCanvasElement>('.main-cv')
  put({
    dims: qa('.dim').length,
    idx: qa('.idx').length,
    zt: qa('.tbl-scroll .zt-row').length,
    tags: qa('.tags .t').length,
    layers: qa('.layer input').length,
    canvasW: cv?.width ?? 0,
    canvasH: cv?.height ?? 0,
    score: q('.gauge-txt .v')?.textContent ?? '',
    level: q('.gauge-txt .l span')?.textContent ?? '',
    posture: q('.gauge-txt .pst')?.textContent ?? '',
    hist: qa('.hist-item').length,
    secCards: qa('.sec').length,
    secCv: qa('.sec canvas').length,
    miniCv: qa('.mcard canvas').length,
    gk: qa('.gk-chip').length,
    verdict: q('.gk-verdict')?.textContent ?? '',
    scrollW: document.body.scrollWidth,
    clientW: document.documentElement.clientWidth,
  })
}

async function probe3(): Promise<void> {
  const J = (c: string): string => {
    const v = vpOf(c)
    return v ? `${v.span}@${v.end}` : 'none'
  }
  const code = store.curCode
  put(`vp ${J(code)}`)
  panBy(code, -20)
  put(`pan ${J(code)}`)
  zoomBy(code, 0.5, null)
  put(`zoom ${J(code)}`)
  resetVp(code)
  put(`reset ${J(code)}`)

  const second = store.data?.indices[2]?.code
  if (second) {
    store.curCode = second
    await nextTick()
    put(`code=${store.curCode} / ${q('.chart-grid .card-h h3')?.textContent ?? ''}`)
  }
  // Vue 是异步更新，弹窗要等一拍再查 DOM
  openModal(store.curCode)
  await nextTick()
  put(`modal=${q('.modal') ? 'on' : 'off'} / ${q('.modal-h h3')?.textContent ?? ''}`)
  const mc = q<HTMLCanvasElement>('.modal-cv')
  put(`mcanvas=${mc?.width ?? 0}x${mc?.height ?? 0}`)
  put(`mfoot=${q('.modal-foot')?.textContent?.slice(0, 46) ?? ''}`)
  put(`miniCv=${qa('.mcard canvas').length} tabs=${qa('.chart-tabs button').length}`)
  closeModal()
}

async function probe4(): Promise<void> {
  const cv = q<HTMLCanvasElement>('.main-cv')
  if (!cv) {
    put('no canvas')
    return
  }
  const r = cv.getBoundingClientRect()
  const base = {
    bubbles: true,
    clientX: r.left + 300,
    clientY: r.top + 200,
    pointerId: 1,
    pointerType: 'mouse',
    isPrimary: true,
  }
  const code = store.curCode

  cv.dispatchEvent(new PointerEvent('pointerdown', base))
  cv.dispatchEvent(new PointerEvent('pointerup', base))
  await nextTick()
  put(`click modal=${q('.modal') ? 'on' : 'off'}`)
  closeModal()
  await nextTick()

  // 向右拖 = 往前翻（end 变小）；向左拖在「已贴右端」时无位移，验证不到
  const before = vpOf(code)?.end ?? 0
  cv.dispatchEvent(new PointerEvent('pointerdown', base))
  cv.dispatchEvent(
    new PointerEvent('pointermove', { ...base, clientX: r.left + 520, clientY: r.top + 200 }),
  )
  cv.dispatchEvent(
    new PointerEvent('pointerup', { ...base, clientX: r.left + 520, clientY: r.top + 200 }),
  )
  await nextTick()
  put(`drag ${before}->${vpOf(code)?.end ?? 0} modal=${q('.modal') ? 'on' : 'off'}`)

  cv.dispatchEvent(
    new WheelEvent('wheel', {
      bubbles: true,
      cancelable: true,
      deltaY: -120,
      clientX: r.left + 400,
      clientY: r.top + 200,
    }),
  )
  await frame()
  put(`wheel span=${vpOf(code)?.span ?? 0}`)

  cv.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'ArrowLeft' }))
  await frame()
  put(`key end=${vpOf(code)?.end ?? 0}`)

  const mini = qa('.mcard')[1] as HTMLElement | undefined
  mini?.click()
  await nextTick()
  put(`mini click modal=${q('.modal') ? 'on' : 'off'} / ${q('.modal-h h3')?.textContent ?? ''}`)
  closeModal()
}

async function probe5(): Promise<void> {
  put(`cards=${qa('.sec').length} sub=${SEC.value.length} date=${store.sectors?.trade_date ?? ''}`)
  put(`gk=${qa('.gk-chip').length} verdict="${q('.gk-verdict')?.textContent ?? ''}"`)
  // .pill.weak 恒在 DOM，靠 .on 控制显隐 —— 只查带 .on 的才算真的生效
  put(`weak.on=${q('.pill.weak.on') ? 'on' : 'off'} text="${q('.pill.weak')?.textContent?.trim() ?? ''}"`)
  const cards = qa('.sec') as unknown as HTMLElement[]
  const c0 = cards[0]
  if (c0) {
    put(`card0=${c0.querySelector('.nm')?.textContent ?? ''} cv=${c0.querySelector('canvas')?.width ?? 0}`)
    c0.click()
    await nextTick()
    put(`modal=${q('.modal') ? 'on' : 'off'} / ${q('.modal-h h3')?.textContent ?? ''}`)
    const tabs = qa('.chart-tabs button') as unknown as HTMLElement[]
    put(`tabs=${tabs.length} mcv=${q<HTMLCanvasElement>('.modal-cv')?.width ?? 0}`)
    const g8 = tabs[SEC.value.length - 1]
    if (g8) {
      g8.click()
      await nextTick()
      put(`switch=${q('.modal-h h3')?.textContent ?? ''}`)
    }
    closeModal()
  }
}

/** 重扫按钮：验证「点击 → POST /api/rescan → 轮询状态」这条路是通的 */
async function probe6(): Promise<void> {
  const btn = q<HTMLButtonElement>('.scan-btn')
  if (!btn) {
    put('no .scan-btn')
    return
  }
  put(`init disabled=${btn.disabled} text=${(btn.textContent ?? '').trim()}`)
  btn.click()
  await new Promise((r) => setTimeout(r, 1800))
  const tip = q('.scan-tip')
  put({
    disabled: btn.disabled,
    text: (btn.textContent ?? '').trim(),
    tip: (tip?.textContent ?? '').trim(),
    tipCls: tip?.className ?? '',
  })
}

/** 重绘基准：60 次 drawChart 期间 getComputedStyle 被调用多少次。
 * 性能改动的验收依据 —— 取色缓存生效时这个次数应该是 0。
 * 耗时在 headless 的虚拟时钟下不可信，这里只报次数与「确实画了」的证据。 */
function probe9(): void {
  const cv = q<HTMLCanvasElement>('.main-cv')
  if (!cv) {
    put('no canvas')
    return
  }
  const code = store.curCode
  const opt = { layers: store.layers }
  for (let i = 0; i < 3; i++) drawChart(cv, code, opt) // 预热，让 palette 命中缓存

  const orig = window.getComputedStyle.bind(window)
  let calls = 0
  window.getComputedStyle = ((el: Element, pe?: string | null) => {
    calls++
    return orig(el, pe)
  }) as typeof window.getComputedStyle

  const N = 60
  for (let i = 0; i < N; i++) drawChart(cv, code, opt)

  window.getComputedStyle = orig
  const cc = cacheOf(cv)
  put(
    `draw x${N} · getComputedStyle ${calls} 次 · canvas ${cv.clientWidth}x${cv.clientHeight}` +
      ` · 画了 ${cc?.n ?? 0} 根 (${cc?.s0}..${cc?.s1})`,
  )
}

export async function runProbe(): Promise<void> {
  const p = new URLSearchParams(location.search).get('probe')
  if (!p) return
  try {
    if (p === '1') probe1()
    else if (p === '3') await probe3()
    else if (p === '4') await probe4()
    else if (p === '5') await probe5()
    else if (p === '6') await probe6()
    else if (p === '9') probe9()
  } catch (e) {
    put(`ERR ${e instanceof Error ? e.message : String(e)}`)
  }
  const err = (window as unknown as { __err?: string }).__err ?? 'none'
  document.title = `PROBE${p} ${JSON.stringify({ log: out, err })}`
}
