<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import * as api from '../../api';
import type { ImpactReport } from '../../types';

const pack = ref<'saas' | 'fintech' | 'holdco' | 'apac-holdco'>('saas');
const fteCount = ref(5);
const hourlyRate = ref(125);
const closeDays = ref(6);

const report = ref<ImpactReport | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);

// Debounce slider input — 300ms feels live without spamming the endpoint
// on every tick of a drag.
let timer: number | null = null;

async function refresh() {
  loading.value = true;
  error.value = null;
  try {
    report.value = await api.getImpactCalc({
      pack: pack.value,
      fte_count: fteCount.value,
      hourly_rate_usd: hourlyRate.value,
      close_days: closeDays.value,
    });
  } catch (e: unknown) {
    error.value = (e as { error?: string }).error ?? 'failed to compute impact';
    report.value = null;
  } finally {
    loading.value = false;
  }
}

function scheduleRefresh() {
  if (timer !== null) window.clearTimeout(timer);
  timer = window.setTimeout(refresh, 300);
}

watch([pack, fteCount, hourlyRate, closeDays], scheduleRefresh);
onMounted(refresh);

const packLabels: Record<string, string> = {
  saas: 'SaaS startup (50-person)',
  fintech: 'Fintech payments (200-person)',
  holdco: 'Multi-entity holdco (3 entities)',
  'apac-holdco': 'APAC holdco (5 entities, multi-currency)',
};

const hoursSavedPerYearNum = computed(() =>
  report.value ? Number(report.value.time_savings.hours_saved_per_year) : 0,
);
const hoursPerFtePerMonthNum = computed(() =>
  report.value ? Number(report.value.time_savings.hours_saved_per_fte_per_month) : 0,
);
const dollarsSavedPerYearNum = computed(() =>
  report.value ? Number(report.value.roi.annual_dollars_saved) : 0,
);
const totalCostPerYearNum = computed(() =>
  report.value ? Number(report.value.cost.total_cost_per_year_usd) : 0,
);
const roiPctNum = computed(() =>
  report.value ? Number(report.value.roi.roi_pct) : 0,
);
const paybackMonthsNum = computed(() =>
  report.value ? Number(report.value.roi.payback_months) : 0,
);

function fmtMoney(v: number): string {
  return v.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  });
}

function fmtNumber(v: number, digits = 0): string {
  return v.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}
</script>

<template>
  <div class="space-y-4">
    <header>
      <h2 class="text-base sm:text-lg font-semibold text-slate-900">ROI calculator</h2>
      <p class="text-xs text-slate-600 mt-1">
        Computes hours-saved, $ saved, payback months, and ROI % against your seed pack.
        Numbers come from the same
        <code class="font-mono bg-slate-100 px-1 rounded">closegate-engine impact-calc</code>
        CLI used by the case-study docs — every figure is auditable.
      </p>
    </header>

    <div class="rounded-md border border-slate-200 bg-white p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
      <label class="block">
        <span class="text-xs text-slate-600">Seed pack</span>
        <select
          v-model="pack"
          class="mt-1 block w-full rounded-md border-slate-300 text-sm py-2"
        >
          <option v-for="(label, key) in packLabels" :key="key" :value="key">
            {{ label }}
          </option>
        </select>
      </label>

      <label class="block">
        <span class="text-xs text-slate-600 flex justify-between">
          <span>FTE count</span><span class="text-slate-500">{{ fteCount }}</span>
        </span>
        <input
          v-model.number="fteCount"
          type="range"
          min="1"
          max="50"
          step="1"
          class="w-full mt-1"
        />
      </label>

      <label class="block">
        <span class="text-xs text-slate-600 flex justify-between">
          <span>Fully-loaded hourly rate</span><span class="text-slate-500">${{ hourlyRate }}</span>
        </span>
        <input
          v-model.number="hourlyRate"
          type="range"
          min="75"
          max="300"
          step="5"
          class="w-full mt-1"
        />
      </label>

      <label class="block">
        <span class="text-xs text-slate-600 flex justify-between">
          <span>Close days / month</span><span class="text-slate-500">{{ closeDays }}</span>
        </span>
        <input
          v-model.number="closeDays"
          type="range"
          min="3"
          max="10"
          step="1"
          class="w-full mt-1"
        />
      </label>
    </div>

    <div
      v-if="error"
      class="rounded-md border border-rose-300 bg-rose-50 px-3 py-2 text-sm text-rose-900"
    >
      {{ error }}
      <div class="text-xs mt-1 text-rose-700">
        If the pack isn't generated yet, run
        <code class="font-mono bg-rose-100 px-1">python -m seeds.generator --pack {{ pack }} --seed 42 --out seeds/{{ pack }}</code>
        from the engine host.
      </div>
    </div>

    <div v-if="report" class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="rounded-md border border-emerald-200 bg-emerald-50 p-3">
        <div class="text-xs text-emerald-800" title="Annualized hours of controller time saved vs. manual exception triage.">
          Hours saved / year
        </div>
        <div class="text-2xl font-semibold text-emerald-900 mt-1">
          {{ fmtNumber(hoursSavedPerYearNum, 0) }}
        </div>
        <div class="text-[10px] text-emerald-700 mt-1">
          {{ fmtNumber(hoursPerFtePerMonthNum, 1) }} hrs/FTE/month
        </div>
      </div>

      <div class="rounded-md border border-emerald-200 bg-emerald-50 p-3">
        <div class="text-xs text-emerald-800" title="Hours saved × hourly rate, annualized.">
          $ saved / year
        </div>
        <div class="text-2xl font-semibold text-emerald-900 mt-1">
          {{ fmtMoney(dollarsSavedPerYearNum) }}
        </div>
        <div class="text-[10px] text-emerald-700 mt-1">
          vs {{ fmtMoney(totalCostPerYearNum) }} cost
        </div>
      </div>

      <div class="rounded-md border border-indigo-200 bg-indigo-50 p-3">
        <div class="text-xs text-indigo-800" title="(annual $ saved / annual $ cost) × 100. >100% = closegate pays for itself in year one.">
          ROI %
        </div>
        <div class="text-2xl font-semibold text-indigo-900 mt-1">
          {{ fmtNumber(roiPctNum, 0) }}%
        </div>
        <div class="text-[10px] text-indigo-700 mt-1">first year</div>
      </div>

      <div class="rounded-md border border-indigo-200 bg-indigo-50 p-3">
        <div class="text-xs text-indigo-800" title="Months of operating cost recouped by labor savings.">
          Payback
        </div>
        <div class="text-2xl font-semibold text-indigo-900 mt-1">
          {{ fmtNumber(paybackMonthsNum, 1) }} mo
        </div>
        <div class="text-[10px] text-indigo-700 mt-1">at current spend</div>
      </div>
    </div>

    <div v-if="report" class="rounded-md border border-slate-200 bg-white p-4 space-y-3">
      <h3 class="text-sm font-semibold text-slate-900">How this is computed</h3>
      <dl class="text-xs grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1 text-slate-700">
        <dt class="text-slate-500">Pack entries (GL + SL)</dt>
        <dd>{{ report.pack_facts.total_entries }} ({{ report.pack_facts.entity_count }} entities)</dd>
        <dt class="text-slate-500">Exceptions / close</dt>
        <dd>{{ fmtNumber(report.time_savings.exception_count_per_close, 0) }}</dd>
        <dt class="text-slate-500">Manual minutes / exception</dt>
        <dd>{{ report.inputs.manual_minutes_per_exception }} min</dd>
        <dt class="text-slate-500">Automatable fraction</dt>
        <dd>{{ Math.round(report.inputs.automatable_fraction * 100) }}%</dd>
        <dt class="text-slate-500">LLM cost / year</dt>
        <dd>${{ report.cost.llm_cost_per_year_usd }}</dd>
        <dt class="text-slate-500">Infra cost / year</dt>
        <dd>${{ report.cost.infra_cost_per_year_usd }}</dd>
        <dt class="text-slate-500">Audit events / close (est.)</dt>
        <dd>{{ report.soc2_evidence.audit_events_per_close_estimate }}</dd>
        <dt class="text-slate-500">Currencies in pack</dt>
        <dd>{{ report.pack_facts.currencies.join(', ') || '—' }}</dd>
      </dl>

      <details class="text-xs">
        <summary class="cursor-pointer text-slate-600 hover:text-slate-900">
          Citations ({{ report.citations.length }})
        </summary>
        <ul class="mt-2 space-y-1 ml-4 list-disc text-slate-600">
          <li v-for="c in report.citations" :key="c.key ?? c.claim">
            <span class="font-medium text-slate-800">{{ c.claim }}</span> —
            <a v-if="c.url" :href="c.url" target="_blank" rel="noopener" class="text-indigo-700 hover:underline">
              {{ c.source }}
            </a>
            <span v-else>{{ c.source }}</span>
            <span v-if="c.publication_date" class="text-slate-400"> ({{ c.publication_date }})</span>
          </li>
        </ul>
      </details>

      <p class="text-[10px] text-slate-500 italic">
        Reproduce these numbers with
        <code class="font-mono bg-slate-100 px-1 rounded">closegate-engine impact-calc --seed-pack {{ pack }} --fte-count {{ fteCount }} --hourly-rate-usd {{ hourlyRate }} --close-days {{ closeDays }}</code>.
      </p>
    </div>

    <div v-if="loading && !report" class="text-xs text-slate-500">Computing…</div>
  </div>
</template>
