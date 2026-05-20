<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { getEntityOverlap, type ApiError } from '../../api';
import type { EntityOverlapAnalysis, EntityOverlapWindow } from '../../types';
import { fmtTs } from '../../lib/format';

const analysis = ref<EntityOverlapAnalysis | null>(null);
const loadError = ref<string | null>(null);
const expanded = ref(false);

async function refresh() {
  try {
    analysis.value = await getEntityOverlap();
    loadError.value = null;
  } catch (e) {
    const err = e as ApiError;
    // 404 / missing entities.json is not an error — treat as "no overlap".
    if (err.status === 404) {
      analysis.value = null;
      return;
    }
    loadError.value = err.error || 'Failed to load entity overlap';
  }
}

const visible = computed(
  () => analysis.value !== null && analysis.value.has_overlap,
);

const summaryLine = computed(() => {
  if (!analysis.value || !analysis.value.has_overlap) return '';
  const wins: EntityOverlapWindow[] = analysis.value.overlap_windows;
  const totalGap = wins.reduce((sum, w) => sum + w.duration_hours, 0);
  const straddles = wins.some(w => w.straddles_utc_midnight);
  const entityNames = analysis.value.entity_closes
    .map(c => c.name)
    .join(' · ');
  return [
    `${analysis.value.entity_closes.length} entities`,
    `${wins.length} overlap window${wins.length === 1 ? '' : 's'}`,
    `${totalGap.toFixed(1)}h total gap`,
    straddles ? 'crosses UTC midnight' : null,
    `(${entityNames})`,
  ]
    .filter(Boolean)
    .join(' · ');
});

onMounted(refresh);
</script>

<template>
  <div
    v-if="visible && analysis"
    class="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
  >
    <div class="flex items-baseline justify-between gap-3">
      <div class="flex items-baseline gap-2">
        <span class="text-base">⚠</span>
        <div>
          <div class="font-semibold">
            Multi-timezone close window detected — period {{ analysis.period_end_date }}
          </div>
          <div class="text-xs mt-0.5 text-amber-800">{{ summaryLine }}</div>
        </div>
      </div>
      <button
        class="text-xs underline text-amber-900 hover:text-amber-700 shrink-0"
        @click="expanded = !expanded"
      >
        {{ expanded ? 'Hide' : 'Details' }}
      </button>
    </div>

    <div v-if="expanded" class="mt-3 space-y-3">
      <div>
        <div class="text-[11px] uppercase tracking-wide text-amber-700 font-semibold">
          Close instants (UTC)
        </div>
        <ul class="mt-1 text-xs space-y-1">
          <li
            v-for="c in analysis.entity_closes"
            :key="c.entity_id"
            class="flex items-baseline justify-between font-mono"
          >
            <span>{{ c.name }} ({{ c.timezone }} {{ c.cutoff_time }})</span>
            <span>{{ fmtTs(c.close_at_utc) }} UTC</span>
          </li>
        </ul>
      </div>

      <div>
        <div class="text-[11px] uppercase tracking-wide text-amber-700 font-semibold">
          Overlap windows
        </div>
        <ul class="mt-1 text-xs space-y-2">
          <li
            v-for="(w, i) in analysis.overlap_windows"
            :key="i"
            class="border-l-2 pl-2"
            :class="w.straddles_utc_midnight ? 'border-rose-400' : 'border-amber-300'"
          >
            <div class="font-mono">
              {{ fmtTs(w.earliest_close) }} → {{ fmtTs(w.latest_close) }}
              <span class="text-amber-700">({{ w.duration_hours }}h)</span>
              <span
                v-if="w.straddles_utc_midnight"
                class="ml-2 text-rose-700 font-semibold uppercase tracking-wide"
              >
                straddles utc midnight
              </span>
            </div>
            <div class="text-amber-800 mt-0.5">
              Closed: <span class="font-mono">{{ w.entities_already_closed.join(', ') }}</span>
              · Still open: <span class="font-mono">{{ w.entities_still_open.join(', ') }}</span>
            </div>
            <div class="text-amber-700 italic mt-0.5">
              Transactions posted in this window land "in period" for the open
              entities and "out of period" for the closed ones — the controller
              decides whether to fold or hold.
            </div>
          </li>
        </ul>
      </div>
    </div>
  </div>

  <div
    v-else-if="loadError"
    class="rounded-md border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-900"
  >
    Multi-tz overlap check failed: {{ loadError }}
  </div>
</template>
