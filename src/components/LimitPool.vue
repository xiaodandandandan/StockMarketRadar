<script setup lang="ts">
/** 涨跌停生态：涨停梯队与连板高度 —— 赚钱效应比指数点位更早反映分歧 */
import { computed } from 'vue'
import { LIM } from '@/lib/store'

const zt = computed(() => LIM.value.zt_n || 0)
const dt = computed(() => LIM.value.dt_n || 0)
const list = computed(() => LIM.value.zt ?? [])
</script>

<template>
  <div class="card">
    <div class="card-h">
      <h3>涨跌停生态</h3>
      <span class="sub">涨停 {{ zt }} · 跌停 {{ dt }}</span>
    </div>

    <div class="bar2">
      <div :style="{ flex: zt || 1, background: 'var(--up)' }">涨停 {{ zt }}</div>
      <div :style="{ flex: Math.max(1, dt), background: 'var(--down)' }">跌停 {{ dt }}</div>
    </div>

    <div style="padding: 0 0 6px">
      <div
        class="zt-row"
        style="color: var(--dim); font-size: 10px; border-bottom: 1px solid var(--line)"
      >
        <span>涨停梯队</span><span>板块 · 连板</span>
      </div>
    </div>

    <div class="tbl-scroll" style="max-height: 300px">
      <div v-for="z in list" :key="z.name" class="zt-row">
        <span>
          {{ z.name }}
          <span v-if="z.lb > 1" class="lb">{{ z.lb }}连板</span>
        </span>
        <span class="num" style="color: var(--dim)">{{ z.reason ?? '' }}</span>
      </div>
    </div>
  </div>
</template>
