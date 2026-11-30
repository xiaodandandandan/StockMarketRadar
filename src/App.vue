<script setup lang="ts">
/**
 * 页面装配层：只负责加载数据、初始化主题、按区块排列组件。
 *
 * 顺序是刻意的：评分 → 指数卡 → 缠论缩略图 → 板块走势与资金 → 主图 →
 * 涨跌停 / 题材 → 口径。上面看结论，往下逐层看依据。
 */
import { nextTick, onMounted, watch } from 'vue'
import { applyTheme, loadAll, openModal, SEC, store } from '@/lib/store'

import AppHeader from './components/AppHeader.vue'
import SignalPanel from './components/SignalPanel.vue'
import IndexCards from './components/IndexCards.vue'
import MiniChanGrid from './components/MiniChanGrid.vue'
import SectorBoard from './components/SectorBoard.vue'
import MainChart from './components/MainChart.vue'
import StructureSide from './components/StructureSide.vue'
import LimitPool from './components/LimitPool.vue'
import ThemeAmount from './components/ThemeAmount.vue'
import AppFooter from './components/AppFooter.vue'
import ChartModal from './components/ChartModal.vue'

const THEME_KEY = 'mb-theme'

/** 主题优先级：URL 参数 > 本地记忆 > 深色 */
function initTheme(): void {
  const q = /[?&]theme=(light|dark)/.exec(location.search)
  const saved = localStorage.getItem(THEME_KEY)
  const t = q ? (q[1] as 'dark' | 'light') : saved === 'light' ? 'light' : 'dark'
  applyTheme(t)
}

/**
 * 自检入口：?probe=N 时按需加载探针模块（单独 chunk，正常访问不加载）。
 * 改完样式或组件后跑一遍，比人工翻 9 张 canvas 靠谱。
 */
async function maybeProbe(): Promise<void> {
  if (!/[?&]probe=/.test(location.search)) return
  const m = await import('./devtools/probe')
  m.runProbe()
}

onMounted(async () => {
  ;(window as unknown as { __err?: string }).__err = 'none'
  window.onerror = (m, _src, l) => {
    ;(window as unknown as { __err?: string }).__err = `${String(m)} @${l}`
  }
  initTheme()
  await loadAll()

  // ?open=000001 / ?open=nasdaq 直接打开某标的弹窗，方便贴链接讨论
  const om = /[?&]open=([A-Za-z0-9._-]+)/.exec(location.search)
  if (om) {
    // 允许用短名（nasdaq / oil / bank），不必记 GLBNASDAQ 这种代码
    const hit = SEC.value.find((x) => x.code === om[1] || x.key === om[1])
    openModal(hit?.code ?? om[1])
  }

  await nextTick()
  await maybeProbe()
})

watch(
  () => store.theme,
  (t) => localStorage.setItem(THEME_KEY, t),
)
</script>

<template>
  <AppHeader />

  <div v-if="store.loading" class="wrap">
    <div class="state">正在加载行情数据 …</div>
  </div>

  <div v-else-if="store.error" class="wrap">
    <div class="state">
      数据加载失败：{{ store.error }}<br /><br />
      先跑一次采集：<code>python scripts/collect.py</code> 与
      <code>python scripts/sectors.py</code>，产出会写到 <code>public/</code>。
    </div>
  </div>

  <div v-else class="wrap">
    <SignalPanel />
    <IndexCards />
    <MiniChanGrid />
    <SectorBoard />

    <div class="chart-grid">
      <MainChart />
      <StructureSide />
    </div>

    <div class="emo-grid">
      <LimitPool />
      <ThemeAmount />
    </div>

    <AppFooter />
  </div>

  <ChartModal />
</template>
