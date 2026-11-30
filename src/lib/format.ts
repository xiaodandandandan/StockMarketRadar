/** 展示层格式化：全部按「拿不到就给破折号」处理，不抛错、不显示 undefined */

export const fmt = (v: number | null | undefined, d = 2): string =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : Number(v).toFixed(d)

/** 涨跌幅：带符号、固定两位 */
export const pctTxt = (v: number | null | undefined): string =>
  v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`

/** A 股口径：涨红跌绿 */
export const cls = (v: number | null | undefined): 'up' | 'down' | 'neu' =>
  v != null && v > 0 ? 'up' : v != null && v < 0 ? 'down' : 'neu'

/** 金额（元 → 亿） */
export const yi = (v: number | null | undefined): string =>
  v === null || v === undefined ? '—' : `${(v / 1e8).toFixed(0)}亿`

/** 小数位自适应：3.6 显示 3.6，17.0 显示 17 */
export const scoreTxt = (v: number): string => (v % 1 ? fmt(v, 1) : fmt(v, 0))

const SHORT: Record<string, string> = {
  上证指数: '上证',
  深证成指: '深证',
  创业板指: '创业板',
  科创50: '科创50',
  沪深300: '沪深300',
  纳斯达克: '纳指',
  日经225: '日经',
  韩国综合: '韩综',
  原油主连: '原油',
}

/** 标签页用的短名 */
export const shortName = (n: string): string => SHORT[n] ?? n

/** MM-DD HH:MM → 只留日期个月日；原样兜底 */
export const clock = (d?: string): string => (d ? d.slice(5) : '')
