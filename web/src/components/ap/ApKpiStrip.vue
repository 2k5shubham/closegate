<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fmtUsd } from '../../lib/format';
import { getApKpiHistory, type ApiError } from '../../api';
import type { ApKpiHistoryResponse, ApKpiPeriod } from '../../types';
import KpiSparkline from '../workspace/KpiSparkline.vue';

const history = ref<ApKpiHistoryResponse | null>(null);
const loadError = ref<string | null>(null);

const latest = computed<ApKpiPeriod | null>(() => {
  const periods = history.value?.periods ?? [];
  return periods.length > 0 ? periods[periods.length - 1] : null;
});

const invoiceCountHistory = computed(() =>
  (history.value?.periods ?? []).map((p) => p.invoice_count),
);
const pendingHistory = computed(() =>
  (history.value?.periods ?? []).map((p) => p.pending_approvals),
);
const exceptionsHistory = computed(() =>
  (history.value?.periods ?? []).map((p) => p.exceptions),
);
const exposureHistory = computed(() =>
  (history.value?.periods ?? []).map((p) => Number(p.exposure_usd) || 0),
);
const historyLabels = computed(() => (history.value?.periods ?? []).map((p) => p.period));

const exposure = computed(() => Number(latest.value?.exposure_usd ?? 0));
const dpo = computed(() => latest.value?.dpo);
const aging030 = computed(() => latest.value?.aging_0_30 ?? 0);
const aging3060 = computed(() => latest.value?.aging_30_60 ?? 0);
const aging60plus = computed(() => latest.value?.aging_60_plus ?? 0);

async function loadHistory() {
  try {
    history.value = await getApKpiHistory();
    loadError.value = null;
  } catch (e) {
    const err = e as ApiError;
    loadError.value = err?.error ?? 'Failed to load AP KPI history';
    history.value = { periods: [] };
  }
}

onMounted(() => {
  void loadHistory();
});
</script>

<template>
  <div class="space-y-3">
    <!-- Top strip: headline counts mirroring recon shape -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="flex items-baseline justify-between">
          <div class="text-xs text-slate-500 uppercase tracking-wide">Invoices</div>
          <KpiSparkline
            v-if="invoiceCountHistory.length > 0"
            :values="invoiceCountHistory"
            :labels="historyLabels"
            color-class="text-slate-500"
          />
        </div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-slate-900">
          {{ latest?.invoice_count ?? 0 }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="flex items-baseline justify-between">
          <div class="text-xs text-slate-500 uppercase tracking-wide">Pending approval</div>
          <KpiSparkline
            v-if="pendingHistory.length > 0"
            :values="pendingHistory"
            :labels="historyLabels"
            color-class="text-amber-500"
          />
        </div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-amber-700">
          {{ latest?.pending_approvals ?? 0 }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="flex items-baseline justify-between">
          <div class="text-xs text-slate-500 uppercase tracking-wide">Exceptions</div>
          <KpiSparkline
            v-if="exceptionsHistory.length > 0"
            :values="exceptionsHistory"
            :labels="historyLabels"
            color-class="text-rose-500"
          />
        </div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-rose-700">
          {{ latest?.exceptions ?? 0 }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="flex items-baseline justify-between">
          <div class="text-xs text-slate-500 uppercase tracking-wide">Unpaid exposure</div>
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

    <!-- Second row: aging buckets + DPO (AP-native metrics) -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="text-xs text-slate-500 uppercase tracking-wide">Aging 0–30</div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-emerald-700">
          {{ aging030 }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="text-xs text-slate-500 uppercase tracking-wide">Aging 30–60</div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-amber-700">
          {{ aging3060 }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="text-xs text-slate-500 uppercase tracking-wide">Aging 60+</div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-rose-700">
          {{ aging60plus }}
        </div>
      </div>
      <div class="rounded-lg bg-white border border-slate-200 px-3 sm:px-4 py-3">
        <div class="text-xs text-slate-500 uppercase tracking-wide">DPO (days)</div>
        <div class="text-xl sm:text-2xl font-semibold tabular-nums text-slate-900">
          <span v-if="dpo != null">{{ dpo.toFixed(1) }}</span>
          <span v-else class="text-slate-400">—</span>
        </div>
        <div class="text-xs text-slate-400 mt-0.5">Days payable outstanding</div>
      </div>
    </div>

    <div v-if="loadError" class="text-xs text-rose-600">{{ loadError }}</div>
  </div>
</template>
