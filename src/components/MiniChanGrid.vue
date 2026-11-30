<script setup lang="ts">
/** 五大指数缠论缩略图：全量视图，只画笔与中枢，点击放大 */
import { IDX, openModal, store } from '@/lib/store'
import { cls, fmt, pctTxt } from '@/lib/format'
import ChanChart from './ChanChart.vue'
import PosTag from './PosTag.vue'

const POS_CN: Record<string, string> = { above: '中枢上', inside: '中枢内', below: '中枢下' }
</script>

<template>
  <div class="card mt16">
    <div class="card-h">
      <h3>五大指数缠论结构</h3>
      <span class="sub">笔 / 中枢 / 当前位置　点击任一放大</span>
    </div>
    <div class="mini-grid">
      <div
        v-for="x in IDX"
        :key="x.code"
        class="mcard"
        :class="{ on: x.code === store.curCode }"
        :data-code="x.code"
        @click="openModal(x.code)"
      >
        <div class="mh">
          <span class="nm">{{ x.name }}</span>
          <PosTag :pos="x.pos" />
          <span v-if="x.sig" class="tag gold" style="margin-left: auto">{{ x.sig.type }}</span>
        </div>
        <ChanChart :code="x.code" mini :clickable="false" />
        <div class="mf num">
          <span>{{ fmt(x.price, 2) }}</span>
          <span :class="cls(x.pct)">{{ pctTxt(x.pct) }}</span>
          <span style="margin-left: auto">ZG {{ fmt(x.zg, 2) }}</span>
          <span>ZD {{ fmt(x.zd, 2) }}</span>
        </div>
        <div class="ms">
          {{ x.bi_dir === 'up' ? '向上笔' : '向下笔' }} ·
          {{ POS_CN[x.pos] ?? '—' }} · 量比 {{ fmt(x.vol_ratio, 2) }} ·
          {{ x.sig ? x.sig.type : '无买点' }}
        </div>
      </div>
    </div>
  </div>
</template>
