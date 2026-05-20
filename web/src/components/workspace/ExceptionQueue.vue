<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useReconStore } from '../../stores/recon';
import { daysSince, fmtAmount, fmtTs } from '../../lib/format';

const props = defineProps<{ search?: string }>();
const emit = defineEmits<{ (e: 'update:search', v: string): void }>();

const recon = useReconStore();

// Local mirror of the prop so the input is bound; emits up so the parent
// can keep filter state if it wants to.
const localSearch = ref(props.search ?? '');
function setSearch(v: string) {
  localSearch.value = v;
  emit('update:search', v);
}

// --- Quick severity filter ---
type SeverityFilter = 'all' | 'high' | 'med' | 'low' | 'aged';
const severityFilter = ref<SeverityFilter>('all');

onMounted(() => {
  void recon.loadExceptions();
});

interface RankedEntry {
  e: typeof recon.exceptions[number];
  age: number;
  severity: 'high' | 'med' | 'low';
}

const allRanked = computed<RankedEntry[]>(() =>
  [...recon.exceptions]
    .sort((a, b) => Math.abs(b.amount) - Math.abs(a.amount))
    .map((e) => {
      const age = daysSince(e.ts);
      const big = Math.abs(e.amount) > 50_000;
      const aged = age > 5;
      const severity: 'high' | 'med' | 'low' =
        big && aged ? 'high' : big || aged ? 'med' : 'low';
      return { e, age, severity };
    }),
);

const ranked = computed<RankedEntry[]>(() => {
  const q = localSearch.value.trim().toLowerCase();
  return allRanked.value.filter((r) => {
    // Period + brush filters from the recon store.
    if (recon.dateRangeFilter || recon.selectedPeriod) {
      if (!recon.dateMatchesFilter(r.e.ts)) return false;
    }
    if (severityFilter.value === 'aged' && r.age <= 5) return false;
    if (
      severityFilter.value !== 'all' &&
      severityFilter.value !== 'aged' &&
      r.severity !== severityFilter.value
    ) return false;
    if (q.length > 0) {
      const haystack = [
        r.e.entry_id,
        r.e.account_code,
        r.e.counterparty ?? '',
        r.e.reference ?? '',
      ].join(' ').toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
});

const counts = computed(() => ({
  all: allRanked.value.length,
  high: allRanked.value.filter((r) => r.severity === 'high').length,
  med: allRanked.value.filter((r) => r.severity === 'med').length,
  low: allRanked.value.filter((r) => r.severity === 'low').length,
  aged: allRanked.value.filter((r) => r.age > 5).length,
}));

const filterOptions: { id: SeverityFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'high', label: 'High' },
  { id: 'med', label: 'Med' },
  { id: 'low', label: 'Low' },
  { id: 'aged', label: 'Aged > 5d' },
];

const severityClass = (s: 'high' | 'med' | 'low') =>
  ({
    high: 'bg-rose-50 border-rose-200 text-rose-900',
    med: 'bg-amber-50 border-amber-200 text-amber-900',
    low: 'bg-slate-50 border-slate-200 text-slate-700',
  }[s]);

const severityBadge = (s: 'high' | 'med' | 'low') =>
  ({ high: 'HIGH', med: 'MED', low: 'LOW' }[s]);
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
      <h2 class="font-medium text-slate-900">Exceptions queue</h2>
      <span class="text-xs text-slate-500">
        showing {{ ranked.length }} of {{ allRanked.length }}
      </span>
    </header>

    <div class="px-4 py-2 border-b border-slate-100 space-y-2">
      <div class="relative">
        <input
          :value="localSearch"
          type="text"
          placeholder="Filter by id, account, counterparty, reference…"
          class="w-full text-xs px-3 py-1.5 border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-slate-400 pr-8"
          @input="setSearch(($event.target as HTMLInputElement).value)"
        />
        <button
          v-if="localSearch"
          class="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 text-xs"
          @click="setSearch('')"
        >✕</button>
      </div>
      <div class="flex flex-wrap gap-1 text-xs">
        <button
          v-for="opt in filterOptions"
          :key="opt.id"
          class="px-2 py-0.5 rounded-full border transition tabular-nums"
          :class="severityFilter === opt.id
            ? 'bg-slate-900 text-white border-slate-900'
            : 'border-slate-300 text-slate-600 hover:bg-slate-100'"
          @click="severityFilter = opt.id"
        >
          {{ opt.label }}
          <span class="opacity-70 ml-1">{{ counts[opt.id] }}</span>
        </button>
      </div>
    </div>

    <div v-if="allRanked.length === 0" class="px-4 py-8 text-center text-sm text-slate-500">
      No exceptions. Run a recon pass or wait for new entries to land.
    </div>
    <div v-else-if="ranked.length === 0" class="px-4 py-8 text-center text-sm text-slate-500">
      No exceptions under the current filter.
      <button class="underline ml-1" @click="setSearch(''); severityFilter = 'all'">Clear</button>
    </div>
    <ul v-else class="divide-y divide-slate-100">
      <li
        v-for="r in ranked"
        :key="r.e.entry_id"
        class="px-4 py-3 flex items-start gap-3"
        :class="severityClass(r.severity)"
      >
        <span
          class="inline-block px-2 py-0.5 rounded text-[10px] font-bold tracking-wide"
          :class="severityClass(r.severity)"
        >
          {{ severityBadge(r.severity) }}
        </span>
        <div class="flex-1 min-w-0">
          <div class="flex items-baseline justify-between gap-3">
            <div class="font-mono text-xs text-slate-700">{{ r.e.entry_id }}</div>
            <div class="font-semibold tabular-nums text-slate-900">
              {{ fmtAmount(r.e.amount, r.e.currency) }}
            </div>
          </div>
          <div class="flex items-baseline justify-between gap-3 text-xs mt-0.5">
            <div class="text-slate-600">
              {{ r.e.account_code }} · {{ r.e.counterparty || '—' }} · ref {{ r.e.reference || '—' }}
            </div>
            <div class="text-slate-500 tabular-nums">
              {{ fmtTs(r.e.ts) }} · {{ r.age }}d ago
            </div>
          </div>
        </div>
      </li>
    </ul>
  </section>
</template>
