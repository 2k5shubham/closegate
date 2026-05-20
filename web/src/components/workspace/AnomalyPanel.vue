<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { getAnomalies, type ApiError } from '../../api';
import type { AnomaliesResponse, AnomalySeverity, AnomalySignal } from '../../types';

const data = ref<AnomaliesResponse | null>(null);
const loadError = ref<string | null>(null);
const expandedSignals = ref<Set<number>>(new Set());
const dismissed = ref<Set<string>>(new Set());   // local session-only

async function refresh() {
  try {
    loadError.value = null;
    data.value = await getAnomalies();
  } catch (e) {
    const err = e as ApiError;
    loadError.value = err.error ?? 'Failed to load anomalies';
  }
}

onMounted(refresh);

function toggle(i: number) {
  if (expandedSignals.value.has(i)) expandedSignals.value.delete(i);
  else expandedSignals.value.add(i);
  expandedSignals.value = new Set(expandedSignals.value);
}

function signalKey(s: AnomalySignal): string {
  return `${s.signal}:${s.linked_entry_ids.join(',')}`;
}

function dismiss(s: AnomalySignal) {
  dismissed.value.add(signalKey(s));
  dismissed.value = new Set(dismissed.value);
}

const visible = computed<AnomalySignal[]>(() =>
  (data.value?.signals ?? []).filter(s => !dismissed.value.has(signalKey(s))),
);

const counts = computed(() => {
  const c: Record<AnomalySeverity, number> = { HIGH: 0, MEDIUM: 0, LOW: 0 };
  for (const s of visible.value) c[s.severity]++;
  return c;
});

const labelForSignal: Record<string, string> = {
  DUPLICATE_REFERENCE: 'Duplicate reference',
  SENSITIVE_ACCOUNT_POSTING: 'Sensitive account',
  ROUND_FAT_FINGER: 'Fat-finger near threshold',
};

function signalLabel(s: AnomalySignal): string {
  return labelForSignal[s.signal] ?? s.signal;
}

function badgeClass(sev: AnomalySeverity): string {
  return {
    HIGH: 'bg-rose-100 text-rose-800 border-rose-300',
    MEDIUM: 'bg-amber-100 text-amber-800 border-amber-300',
    LOW: 'bg-slate-100 text-slate-700 border-slate-300',
  }[sev];
}

function cardClass(sev: AnomalySeverity): string {
  return {
    HIGH: 'border-rose-200 bg-rose-50',
    MEDIUM: 'border-amber-200 bg-amber-50',
    LOW: 'border-slate-200 bg-white',
  }[sev];
}
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
      <div class="flex items-baseline gap-2">
        <h2 class="font-medium text-slate-900">Anomaly signals</h2>
        <span v-if="data" class="text-xs text-slate-500">
          {{ visible.length }} active
          <template v-if="counts.HIGH > 0"> · <span class="text-rose-700 font-medium">{{ counts.HIGH }} HIGH</span></template>
          <template v-if="counts.MEDIUM > 0"> · <span class="text-amber-700">{{ counts.MEDIUM }} MED</span></template>
          <template v-if="counts.LOW > 0"> · <span class="text-slate-600">{{ counts.LOW }} LOW</span></template>
        </span>
      </div>
      <button
        class="text-xs text-slate-500 hover:text-slate-900"
        @click="refresh"
      >
        Refresh
      </button>
    </header>

    <div v-if="loadError" class="px-4 py-3 text-xs text-rose-700 bg-rose-50">
      {{ loadError }}
    </div>

    <div v-else-if="!data" class="px-4 py-6 text-center text-sm text-slate-500">
      Loading…
    </div>

    <div v-else-if="visible.length === 0" class="px-4 py-6 text-center text-sm text-slate-500">
      No active anomaly signals. Detectors run against current entries —
      materiality ${{ data.materiality_threshold_usd }}, sensitive accounts:
      <code class="font-mono">{{ data.sensitive_accounts.join(', ') || '(none)' }}</code>.
    </div>

    <ul v-else class="divide-y divide-slate-100">
      <li
        v-for="(s, i) in visible"
        :key="signalKey(s)"
        class="px-4 py-3 border-l-4"
        :class="cardClass(s.severity)"
      >
        <div class="flex items-baseline justify-between gap-3">
          <div class="flex items-baseline gap-2 flex-wrap min-w-0">
            <span
              class="inline-block px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide border"
              :class="badgeClass(s.severity)"
            >
              {{ s.severity }}
            </span>
            <span class="text-sm font-medium text-slate-900">{{ signalLabel(s) }}</span>
            <span class="text-xs text-slate-500 truncate">
              {{ s.linked_entry_ids.length }} entr{{ s.linked_entry_ids.length === 1 ? 'y' : 'ies' }}
              <template v-if="s.linked_account_codes.length">
                · accounts {{ s.linked_account_codes.join(', ') }}
              </template>
            </span>
          </div>
          <div class="flex items-center gap-2 text-xs shrink-0">
            <button
              class="text-slate-500 hover:text-slate-900 underline"
              @click="toggle(i)"
            >
              {{ expandedSignals.has(i) ? 'Hide' : 'Why' }}
            </button>
            <button
              class="text-slate-400 hover:text-slate-700"
              @click="dismiss(s)"
              :title="'Dismiss for this session (audit-logged when M2.6 escalation ships)'"
            >
              ✕
            </button>
          </div>
        </div>

        <div v-if="expandedSignals.has(i)" class="mt-2 space-y-2 text-xs">
          <div class="text-slate-800">{{ s.explanation }}</div>
          <details v-if="Object.keys(s.evidence).length" class="text-slate-600">
            <summary class="cursor-pointer text-[11px] uppercase tracking-wide font-semibold">
              Evidence
            </summary>
            <pre class="mt-1 bg-white border border-slate-200 rounded px-2 py-1 font-mono text-[11px] overflow-x-auto">{{ JSON.stringify(s.evidence, null, 2) }}</pre>
          </details>
          <details v-if="s.linked_entry_ids.length" class="text-slate-600">
            <summary class="cursor-pointer text-[11px] uppercase tracking-wide font-semibold">
              Linked entries ({{ s.linked_entry_ids.length }})
            </summary>
            <ul class="mt-1 font-mono text-[11px] space-y-0.5">
              <li v-for="id in s.linked_entry_ids" :key="id">{{ id }}</li>
            </ul>
          </details>
        </div>
      </li>
    </ul>

    <div
      v-if="dismissed.size > 0"
      class="px-4 py-2 border-t border-slate-100 text-xs text-slate-500 flex items-center justify-between"
    >
      <span>{{ dismissed.size }} dismissed this session</span>
      <button class="underline" @click="dismissed = new Set()">Restore all</button>
    </div>
  </section>
</template>
