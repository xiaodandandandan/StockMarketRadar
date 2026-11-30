<script setup lang="ts">
/** 中枢位置标签：中枢上 / 中枢内 / 中枢下，三处（指数卡、缩略图、板块卡）共用 */
import { computed } from 'vue'
import type { CenPos } from '@/types/market'

const props = defineProps<{ pos: CenPos | string }>()

const MAP: Record<string, { txt: string; cls: string }> = {
  above: { txt: '中枢上', cls: 'up' },
  inside: { txt: '中枢内', cls: 'neu' },
  below: { txt: '中枢下', cls: 'down' },
}

const tag = computed(() => MAP[props.pos] ?? MAP.below)
</script>

<template>
  <span class="tag" :class="tag.cls">{{ tag.txt }}</span>
</template>
