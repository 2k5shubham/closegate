<script setup lang="ts">
import { computed } from 'vue';

const props = defineProps<{
  values: number[];      // chronological (left-to-right oldest → newest)
  labels?: string[];     // optional per-point label (e.g. period YYYY-MM)
  colorClass?: string;   // tailwind text-color class for stroke; defaults to slate
  height?: number;       // default 24
  width?: number;        // default 96
}>();

const w = computed(() => props.width ?? 96);
const h = computed(() => props.height ?? 24);
const stroke = computed(() => props.colorClass ?? 'text-slate-500');

const path = computed(() => {
  const vs = props.values;
  if (vs.length === 0) return '';
  if (vs.length === 1) {
    // Single point — render as a flat line at mid-height so the tile
    // still shows "we have one period of data".
    return `M0,${h.value / 2} L${w.value},${h.value / 2}`;
  }
  const max = Math.max(...vs);
  const min = Math.min(...vs);
  const range = max - min || 1;
  const stepX = w.value / (vs.length - 1);
  const points = vs.map((v, i) => {
    const x = i * stepX;
    const y = h.value - ((v - min) / range) * h.value;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  return 'M' + points.join(' L');
});

const last = computed(() => props.values[props.values.length - 1] ?? 0);
const lastLabel = computed(
  () => props.labels?.[props.labels.length - 1] ?? '',
);
</script>

<template>
  <svg
    :width="w"
    :height="h"
    :viewBox="`0 0 ${w} ${h}`"
    fill="none"
    class="inline-block align-middle"
    :class="stroke"
    role="img"
    :aria-label="
      lastLabel
        ? `Sparkline trend ending ${lastLabel} at ${last}`
        : `Sparkline trend, latest value ${last}`
    "
  >
    <path :d="path" stroke="currentColor" stroke-width="1.5" />
    <!-- Last-point dot for emphasis -->
    <circle
      v-if="values.length > 0"
      :cx="w"
      :cy="
        values.length === 1
          ? h / 2
          : h - ((last - Math.min(...values)) /
              (Math.max(...values) - Math.min(...values) || 1)) * h
      "
      r="1.5"
      fill="currentColor"
    />
  </svg>
</template>
