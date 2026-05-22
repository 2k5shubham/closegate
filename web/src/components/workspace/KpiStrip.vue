<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useReconStore } from '../../stores/recon';
import { fmtUsd } from '../../lib/format';
import { getKpiHistory, type ApiError } from '../../api';
import type { KpiHistoryResponse } from '../../types';
import KpiSparkline from './KpiSparkline.vue';

const recon = useReconStore();

const entries = computed(() => recon.status?.entries_by_state ?? {});
const matches = computed(() => recon.status?.matches_by_state ?? {});

const confirmed = computed(() => matches.value.CONFIRMED ?? 0);
const proposed = computed(() => matches.value.PROPOSED_MATCH ?? 0);
const unmatched = computed(() => entries.value.UNMATCHED ?? 0);
const exceptions = computed(() => entries.value.EXCEPTION ?? 0);
const exposure = computed(() => recon.status?.gl_total_exposure_usd ?? 0);
const aboveThreshold = computed(() => recon.aboveThresholdCount);

// Phase B — sparklines (last 6 closes)
const history = ref<KpiHistoryResponse | null>(null);
const confirmedHistory = computed(() =>
  (history.value?.periods ?? []).map(p => p.confirmed),
);
const proposedHistory = computed(() =>
  (history.value?.periods ?? []).map(p => p.proposed),
);
const exposureHistory = computed(() =>
  (history.value?.periods ?? []).map(p => Number(p.exposure_usd) || 0),
);
const historyLabels = computed(() =>
  (history.value?.periods ?? []).map(p => p.period),
);

async function loadHistory() {
  try {
    history.value = await getKpiHistory();
  } catch (_e) {
    // Sparklines are best-effort — surface as silently-empty rather than
    // erroring the whole KPI strip.
    history.value = { periods: [] };
  }
}

onMounted(() => {
  void recon.refreshStatus();
  recon.startPolling();
  void loadHistory();
});
onUnmounted(() => recon.stopPolling());
</script>

<template>
  <div class="grid grid-cols-2 md:grid-cols-6 gap-3">
    <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
      <div class="flex items-baseline justify-between">
        <div class="text-xs text-slate-500 uppercase tracking-wide">Confirmed</div>
        <KpiSparkline
          v-if="confirmedHistory.length > 0"
          :values="confirmedHistory"
          :labels="historyLabels"
          color-class="text-emerald-500"
        />
      </div>
      <div class="text-xl sm:text-2xl font-semibold tabular-nums text-emerald-700">{{ confirmed }}</div>
    </div>
    <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
      <div class="flex items-baseline justify-between">
        <div class="text-xs text-slate-500 uppercase tracking-wide">Awaiting review</div>
        <KpiSparkline
          v-if="proposedHistory.length > 0"
          :values="proposedHistory"
          :labels="historyLabels"
          color-class="text-amber-500"
        />
      </div>
      <div class="text-xl sm:text-2xl font-semibold tabular-nums text-amber-700">{{ proposed }}</div>
      <div v-if="aboveThreshold > 0" class="text-xs text-amber-700 mt-0.5">
        {{ aboveThreshold }} above threshold
      </div>
    </div>
    <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
      <div class="text-xs text-slate-500 uppercase tracking-wide">Unmatched</div>
      <div class="text-xl sm:text-2xl font-semibold tabular-nums text-slate-700">{{ unmatched }}</div>
    </div>
    <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
      <div class="text-xs text-slate-500 uppercase tracking-wide">Exceptions</div>
      <div class="text-xl sm:text-2xl font-semibold tabular-nums text-rose-700">{{ exceptions }}</div>
    </div>
    <div class="rounded-lg bg-white border border-slate-200 px-4 py-3 col-span-2">
      <div class="flex items-baseline justify-between">
        <div class="text-xs text-slate-500 uppercase tracking-wide">GL Exposure (USD)</div>
        <KpiSparkline
          v-if="exposureHistory.length > 0"
          :values="exposureHistory"
          :labels="historyLabels"
          color-class="text-slate-500"
        />
      </div>
      <div class="text-xl sm:text-2xl font-semibold tabular-nums text-slate-900">
        {{ fmtUsd(exposure, { compact: true }) }}
      </div>
      <div class="text-xs text-slate-400 tabular-nums mt-0.5">
        {{ fmtUsd(exposure) }}
      </div>
    </div>
  </div>
</template>
