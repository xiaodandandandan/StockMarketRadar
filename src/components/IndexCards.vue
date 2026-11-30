<script setup lang="ts">
/** 五大指数速览卡：点击切换主图标的 */
import { IDX, selectCode, store } from '@/lib/store'
import { cls, fmt, pctTxt } from '@/lib/format'
import PosTag from './PosTag.vue'
</script>

<template>
  <div class="idx-row">
    <div
      v-for="x in IDX"
      :key="x.code"
      class="idx"
      :class="{ on: x.code === store.curCode }"
      :data-code="x.code"
      @click="selectCode(x.code)"
    >
      <div class="n">{{ x.name }} <PosTag :pos="x.pos" /></div>
      <div class="p num">{{ fmt(x.price, 2) }}</div>
      <div class="c num" :class="cls(x.pct)">{{ pctTxt(x.pct) }}</div>
      <div class="meta num">
        <div><b>ZG</b><span>{{ fmt(x.zg, 2) }}</span></div>
        <div><b>ZD</b><span>{{ fmt(x.zd, 2) }}</span></div>
        <div>
          <b>近20日</b><span :class="cls(x.ret20)">{{ pctTxt(x.ret20) }}</span>
        </div>
        <div><b>量能比</b><span>{{ fmt(x.vol_ratio, 2) }}</span></div>
      </div>
      <div v-if="x.sig" style="margin-top: 7px">
        <span class="tag gold">{{ x.sig.type }}</span>
      </div>
    </div>
  </div>
</template>
