<script setup lang="ts">
import { computed } from 'vue'
import { store, toggleTheme } from '@/lib/store'
import { useGlobalSignal } from '@/composables/useGlobalSignal'
import { rs, startRescan } from '@/lib/rescan'

const { pool, weakOn } = useGlobalSignal()

const meta = () => store.data?.meta
const themeLabel = () => (store.theme === 'dark' ? '浅色' : '深色')

/** 交易日距今超过 3 天就标黄 —— 留出周末与短假，不会天天误报 */
const stale = computed(() => {
  const d = meta()?.trade_date
  if (!d) return false
  const t = Date.parse(`${d}T00:00:00`)
  return Number.isNaN(t) ? false : Date.now() - t > 3 * 864e5
})


</script>

<template>
  <header>
    <div class="wrap hd">
      <div class="logo"><b>大盘入场信号</b><span>缠论复盘工作台</span></div>
      <div class="spacer"></div>
      <div class="pill num" :class="{ stale }">交易日 {{ meta()?.trade_date ?? '—' }}</div>
      <div class="pill num">更新 {{ meta()?.generated ?? '—' }}</div>
      <div v-if="rs.tip" class="pill scan-tip" :class="rs.error ? 'bad' : 'good'" :title="rs.log.join('\n')">
        {{ rs.tip }}
      </div>
      <div class="pill weak" :class="{ on: weakOn }">
        ▼ 全球 {{ pool.length }} 指数全跌 · 弱势信号
      </div>
      <button
        class="icon-btn scan-btn"
        :disabled="rs.running"
        :title="rs.running ? `扫描中 · ${rs.step}` : '重跑采集脚本并刷新数据'"
        @click="startRescan()"
      >
        <i v-if="rs.running" class="spin"></i>{{ rs.running ? '扫描中' : '重新扫描' }}
      </button>
      <button class="icon-btn" @click="toggleTheme()">{{ themeLabel() }}</button>
    </div>
  </header>
</template>
