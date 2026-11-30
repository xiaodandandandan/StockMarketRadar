<script setup lang="ts">
/**
 * 入场条件满足度：仪表 + 四维构成 + 四项硬指标核对。
 *
 * 总分恒等于四维之和（不做归一化）；等级另有硬闸门，所以会出现
 * 「分数落在某一档、等级却是更低一档」的情况 —— 这是刻意保留的。
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { drawGauge, scoreColor } from '@/lib/chart'
import { S, store } from '@/lib/store'
import { fmt, scoreTxt } from '@/lib/format'

const cv = ref<HTMLCanvasElement | null>(null)

const score = computed(() => S.value?.score ?? 0)
const color = computed(() => scoreColor(score.value))
const dims = computed(() => S.value?.dims ?? [])
const checks = computed(() => S.value?.checks ?? [])
const passed = computed(() => S.value?.passed ?? checks.value.filter((c) => c.ok).length)
const total = computed(() => S.value?.check_total ?? checks.value.length)

function draw(): void {
  if (cv.value) drawGauge(cv.value, score.value)
}

onMounted(() => nextTick(draw))
watch([score, () => store.theme], () => nextTick(draw))

/** 条形颜色：≥72% 红、≥45% 金、其余绿 —— 与其他区块的涨跌语义区分开 */
const barCls = (s: number, m: number): 'u' | 'm' | 'd' =>
  s / m >= 0.72 ? 'u' : s / m >= 0.45 ? 'm' : 'd'
</script>

<template>
  <div class="hero">
    <div class="card">
      <div class="card-h"><h3>入场条件满足度</h3><span class="sub">四维加权</span></div>
      <div class="gauge-box">
        <div class="gauge">
          <canvas ref="cv"></canvas>
          <div class="gauge-txt">
            <div class="v num" :style="{ color }">{{ fmt(score, 1) }}</div>
            <div class="l" :style="{ color }">
              <span>{{ S?.level ?? '—' }}</span><i class="pst">{{ S?.posture ?? '—' }}</i>
            </div>
          </div>
        </div>
        <div class="gauge-note">{{ S?.text ?? '—' }}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-h">
        <h3>评分构成</h3>
        <span class="sub">结构 40 · 量能 25 · 宽度 20 · 外围 15</span>
      </div>
      <div class="dims">
        <div v-for="d in dims" :key="d.key" class="dim">
          <div class="k">{{ d.key }}</div>
          <div class="bar" :class="barCls(d.score, d.max)">
            <i :style="{ width: `${((d.score / d.max) * 100).toFixed(0)}%` }"></i>
          </div>
          <div class="s num">{{ scoreTxt(d.score) }}<small>/{{ d.max }}</small></div>
          <div class="t">{{ d.text }}</div>
        </div>
      </div>

      <div class="checks-wrap">
        <div class="checks-h">
          <b>入场条件核对</b>
          <span>
            {{ passed }}/{{ total }} 已满足{{ passed === total ? ' · 条件齐备' : '' }}
          </span>
        </div>
        <div class="checks">
          <div
            v-for="c in checks"
            :key="c.k"
            class="chk"
            :class="c.ok ? 'ok' : 'no'"
          >
            <div class="h"><i>{{ c.ok ? '✓' : '✕' }}</i>{{ c.k }}</div>
            <div class="v num">{{ c.now }}</div>
            <div class="n">达标线 {{ c.need }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
