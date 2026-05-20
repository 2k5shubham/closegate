<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import type { Entry, EntryState } from '../../types';
import { fmtUsd } from '../../lib/format';
import { useReconStore } from '../../stores/recon';

// Operations timeline: one column per day, stacked by state, hover for detail.
// Drag across days to brush-select a range that filters the workspace lists.
// A close-period selector in the header scopes the view (defaults to the
// latest period in the data; appears as a label when only one period exists).

const recon = useReconStore();
const hoverIdx = ref<number | null>(null);

// Brush selection state (indices into `buckets`). Final brush is a range
// [start, end] inclusive; once dragged, we translate to ISO dates and put
// it into the recon store.
interface Brush { start: number; end: number; pinned: boolean }
const brush = ref<Brush | null>(null);
const dragging = ref(false);

onMounted(() => {
  void recon.refreshStatus();
  void recon.loadEntries();
  recon.startPolling();
});
onUnmounted(() => {
  // Don't stopPolling — other components may rely on it.
});

// --- Bucketing (filtered by selected period) ---

interface DayBucket {
  date: string;
  total: number;
  byState: Record<EntryState, number>;
  glOnly: number;
}

const inPeriodEntries = computed<Entry[]>(() => {
  if (!recon.selectedPeriod) return recon.entries;
  return recon.entries.filter((e) => e.ts.startsWith(recon.selectedPeriod!));
});

const buckets = computed<DayBucket[]>(() => {
  const map = new Map<string, DayBucket>();
  for (const e of inPeriodEntries.value) {
    const day = e.ts.slice(0, 10);
    if (!map.has(day)) {
      map.set(day, {
        date: day,
        total: 0,
        byState: { UNMATCHED: 0, PROPOSED_MATCH: 0, CONFIRMED: 0, EXCEPTION: 0 },
        glOnly: 0,
      });
    }
    const b = map.get(day)!;
    b.byState[e.state]++;
    b.total++;
    if (e.side === 'GL') b.glOnly++;
  }
  return [...map.values()].sort((a, b) => a.date.localeCompare(b.date));
});

const maxCount = computed(() =>
  buckets.value.reduce((m, b) => Math.max(m, b.total), 0),
);

// --- Chart geometry ---

const CHART_W = 1000;
const CHART_H = 110;
const PAD_T = 4;
const PAD_B = 18;
const PLOT_H = CHART_H - PAD_T - PAD_B;
const BAR_GAP = 2;

const barWidth = computed(() => {
  if (buckets.value.length === 0) return 8;
  return Math.max(
    3,
    (CHART_W - BAR_GAP * (buckets.value.length - 1)) / buckets.value.length,
  );
});

function barX(i: number): number {
  return i * (barWidth.value + BAR_GAP);
}

const STACK: { state: EntryState; color: string; label: string }[] = [
  { state: 'CONFIRMED',      color: '#10b981', label: 'Confirmed' },
  { state: 'PROPOSED_MATCH', color: '#f59e0b', label: 'Proposed' },
  { state: 'UNMATCHED',      color: '#94a3b8', label: 'Unmatched' },
  { state: 'EXCEPTION',      color: '#e11d48', label: 'Exception' },
];

interface BarSeg {
  x: number; y: number; width: number; height: number;
  color: string; state: EntryState; count: number;
}

function segmentsFor(b: DayBucket, i: number): BarSeg[] {
  if (maxCount.value === 0) return [];
  const segs: BarSeg[] = [];
  let yCursor = PAD_T + PLOT_H;
  for (const layer of STACK) {
    const n = b.byState[layer.state];
    if (n === 0) continue;
    const h = (n / maxCount.value) * PLOT_H;
    yCursor -= h;
    segs.push({
      x: barX(i), y: yCursor, width: barWidth.value, height: h,
      color: layer.color, state: layer.state, count: n,
    });
  }
  return segs;
}

// --- Brush ---

function isSelected(i: number): boolean {
  if (!brush.value) return false;
  const lo = Math.min(brush.value.start, brush.value.end);
  const hi = Math.max(brush.value.start, brush.value.end);
  return i >= lo && i <= hi;
}

function segmentOpacity(i: number): number {
  if (brush.value) return isSelected(i) ? 1 : 0.25;
  if (hoverIdx.value === null) return 1;
  return hoverIdx.value === i ? 1 : 0.4;
}

function startBrush(i: number) {
  brush.value = { start: i, end: i, pinned: false };
  dragging.value = true;
}

function extendBrush(i: number) {
  if (!dragging.value || !brush.value) return;
  brush.value = { ...brush.value, end: i };
}

function commitBrush() {
  if (!brush.value) return;
  dragging.value = false;
  const lo = Math.min(brush.value.start, brush.value.end);
  const hi = Math.max(brush.value.start, brush.value.end);
  brush.value = { start: lo, end: hi, pinned: true };
  const range: [string, string] = [buckets.value[lo].date, buckets.value[hi].date];
  recon.setDateRange(range);
}

function clearBrush() {
  brush.value = null;
  dragging.value = false;
  recon.setDateRange(null);
}

function brushSummary(): string {
  if (!brush.value) return '';
  const lo = Math.min(brush.value.start, brush.value.end);
  const hi = Math.max(brush.value.start, brush.value.end);
  const a = buckets.value[lo]?.date;
  const b = buckets.value[hi]?.date;
  if (!a || !b) return '';
  return a === b ? fmtDay(a) : `${fmtDay(a)} – ${fmtDay(b)}`;
}

// --- Axis labels ---

function fmtDay(d: string): string {
  const [, m, dd] = d.split('-');
  const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  return `${months[parseInt(m, 10) - 1]} ${parseInt(dd, 10)}`;
}

const axisLabels = computed(() => {
  const n = buckets.value.length;
  if (n === 0) return [] as Array<{ x: number; text: string; i: number }>;
  const step = Math.max(1, Math.ceil(n / 6));
  return buckets.value
    .map((b, i) => ({ x: barX(i) + barWidth.value / 2, text: fmtDay(b.date), i }))
    .filter((d) => d.i % step === 0 || d.i === n - 1);
});

const dateRange = computed(() => {
  const n = buckets.value.length;
  if (n === 0) return null;
  return `${fmtDay(buckets.value[0].date)} – ${fmtDay(buckets.value[n - 1].date)}`;
});

const hovered = computed<DayBucket | null>(() =>
  hoverIdx.value !== null ? buckets.value[hoverIdx.value] ?? null : null,
);

// --- Period selector ---

function fmtPeriod(p: string): string {
  // YYYY-MM → "Apr 2025"
  const [y, m] = p.split('-');
  const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  return `${months[parseInt(m, 10) - 1]} ${y}`;
}

// --- KPI footer ---

const totalGlExposure = computed(() => recon.status?.gl_total_exposure_usd ?? 0);
const counts = computed(() => ({
  confirmed:      recon.status?.matches_by_state.CONFIRMED       ?? 0,
  proposed:       recon.status?.matches_by_state.PROPOSED_MATCH  ?? 0,
  unmatched:      recon.status?.entries_by_state.UNMATCHED       ?? 0,
  exception:      recon.status?.entries_by_state.EXCEPTION       ?? 0,
  aboveThreshold: recon.aboveThresholdCount,
}));
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 flex items-center justify-between flex-wrap gap-2 border-b border-slate-100">
      <div class="flex items-baseline gap-3 flex-wrap">
        <h2 class="font-medium text-slate-900">Operations timeline</h2>

        <!-- Close-period selector. Renders as a static label with a single
             period; becomes a dropdown when 2+ periods are in the data. -->
        <span v-if="recon.availablePeriods.length === 0" class="text-xs text-slate-400">
          (no entries)
        </span>
        <span
          v-else-if="recon.availablePeriods.length === 1"
          class="text-xs text-slate-700 font-medium"
        >
          {{ fmtPeriod(recon.availablePeriods[0]) }} close
        </span>
        <select
          v-else
          :value="recon.selectedPeriod ?? ''"
          class="text-xs px-2 py-1 border border-slate-300 rounded bg-white"
          @change="recon.setPeriod(($event.target as HTMLSelectElement).value || null)"
        >
          <option v-for="p in recon.availablePeriods" :key="p" :value="p">
            {{ fmtPeriod(p) }} close
          </option>
        </select>

        <span v-if="dateRange" class="text-xs text-slate-500 tabular-nums">
          {{ dateRange }} · {{ inPeriodEntries.length }} entries
        </span>

        <!-- Brush state chip -->
        <span
          v-if="brush"
          class="text-[11px] bg-slate-900 text-white px-2 py-0.5 rounded-full flex items-center gap-1"
        >
          {{ brushSummary() }}
          <button
            type="button"
            class="opacity-80 hover:opacity-100"
            aria-label="Clear range"
            @click="clearBrush"
          >✕</button>
        </span>
      </div>

      <ul class="flex flex-wrap gap-3 text-[11px] text-slate-600">
        <li v-for="layer in STACK" :key="layer.state" class="flex items-center gap-1.5">
          <span class="inline-block w-2.5 h-2.5 rounded-sm" :style="{ background: layer.color }"></span>
          {{ layer.label }}
        </li>
      </ul>
    </header>

    <div class="px-4 py-3 relative">
      <div v-if="recon.entries.length === 0" class="text-xs text-slate-500 py-6 text-center">
        Loading timeline…
      </div>
      <div v-else-if="buckets.length === 0" class="text-xs text-slate-500 py-6 text-center">
        No entries to plot.
      </div>
      <svg
        v-else
        :viewBox="`0 0 ${CHART_W} ${CHART_H}`"
        class="w-full h-28 select-none"
        preserveAspectRatio="none"
        @mouseleave="hoverIdx = null; dragging = false"
        @mouseup="dragging && commitBrush()"
      >
        <line :x1="0" :x2="CHART_W" :y1="PAD_T" :y2="PAD_T" stroke="#e2e8f0" stroke-width="0.5" />
        <line
          :x1="0" :x2="CHART_W"
          :y1="PAD_T + PLOT_H" :y2="PAD_T + PLOT_H"
          stroke="#cbd5e1" stroke-width="0.5"
        />

        <!-- Brush selection band (rendered behind the bars) -->
        <rect
          v-if="brush"
          :x="barX(Math.min(brush.start, brush.end))"
          :y="PAD_T"
          :width="(Math.abs(brush.end - brush.start) + 1) * (barWidth + BAR_GAP) - BAR_GAP"
          :height="PLOT_H"
          fill="#0f172a"
          fill-opacity="0.06"
          stroke="#0f172a"
          stroke-opacity="0.3"
          stroke-width="0.5"
          stroke-dasharray="2 2"
        />

        <g v-for="(b, i) in buckets" :key="b.date">
          <rect
            v-for="seg in segmentsFor(b, i)"
            :key="seg.state"
            :x="seg.x"
            :y="seg.y"
            :width="seg.width"
            :height="seg.height"
            :fill="seg.color"
            :opacity="segmentOpacity(i)"
          />
          <!-- Hover + brush overlay (full-height transparent rect per column) -->
          <rect
            :x="barX(i)"
            :y="PAD_T"
            :width="barWidth"
            :height="PLOT_H"
            fill="transparent"
            class="cursor-crosshair"
            @mouseenter="hoverIdx = i; extendBrush(i)"
            @mousedown.prevent="startBrush(i)"
          />
        </g>

        <g class="text-[8px] fill-slate-500" font-size="8">
          <text
            v-for="lbl in axisLabels"
            :key="lbl.x + lbl.text"
            :x="lbl.x"
            :y="CHART_H - 4"
            text-anchor="middle"
          >{{ lbl.text }}</text>
        </g>
      </svg>

      <div
        v-if="hovered && !dragging"
        class="absolute right-4 top-3 bg-slate-900 text-white text-[11px] rounded-md px-3 py-2 shadow-lg pointer-events-none tabular-nums z-10"
      >
        <div class="font-semibold">{{ fmtDay(hovered.date) }}</div>
        <div class="text-slate-300 mt-0.5">{{ hovered.total }} entries · {{ hovered.glOnly }} GL-side</div>
        <ul class="mt-1.5 space-y-0.5">
          <li v-for="layer in STACK" :key="layer.state" class="flex items-center gap-2">
            <span class="inline-block w-2 h-2 rounded-sm" :style="{ background: layer.color }"></span>
            <span class="text-slate-300">{{ layer.label }}</span>
            <span class="ml-auto" :class="hovered.byState[layer.state] === 0 ? 'text-slate-500' : 'text-white'">
              {{ hovered.byState[layer.state] }}
            </span>
          </li>
        </ul>
      </div>
    </div>

    <div
      v-if="brush"
      class="px-4 pb-2 text-[11px] text-slate-500"
    >
      Lists below filtered to <span class="font-medium text-slate-700">{{ brushSummary() }}</span>.
      <button class="underline ml-1" @click="clearBrush">show full period</button>
    </div>

    <footer class="px-4 py-2 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-5 gap-x-4 gap-y-1 text-xs">
      <div class="flex items-baseline gap-2">
        <span class="text-slate-500">Confirmed</span>
        <span class="font-semibold tabular-nums text-emerald-700">{{ counts.confirmed }}</span>
      </div>
      <div class="flex items-baseline gap-2">
        <span class="text-slate-500">Awaiting review</span>
        <span class="font-semibold tabular-nums text-amber-700">{{ counts.proposed }}</span>
        <span v-if="counts.aboveThreshold" class="text-[10px] text-amber-700">
          ({{ counts.aboveThreshold }} above)
        </span>
      </div>
      <div class="flex items-baseline gap-2">
        <span class="text-slate-500">Unmatched</span>
        <span class="font-semibold tabular-nums text-slate-700">{{ counts.unmatched }}</span>
      </div>
      <div class="flex items-baseline gap-2">
        <span class="text-slate-500">Exceptions</span>
        <span class="font-semibold tabular-nums text-rose-700">{{ counts.exception }}</span>
      </div>
      <div class="flex items-baseline gap-2">
        <span class="text-slate-500">GL exposure</span>
        <span class="font-semibold tabular-nums text-slate-900">{{ fmtUsd(totalGlExposure, { compact: true }) }}</span>
      </div>
    </footer>
  </section>
</template>
