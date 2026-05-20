<script setup lang="ts">
import type { ApSummary, MatchOutcome } from '../../types';

const props = defineProps<{ summary: ApSummary | null }>();

const _outcomeOrder: MatchOutcome[] = [
  'OK',
  'PRICE_VARIANCE',
  'QUANTITY_VARIANCE',
  'PO_NOT_FOUND',
  'GR_NOT_FOUND',
  'VENDOR_MISMATCH',
  'VENDOR_BANK_CHANGE',
];

function outcomeColor(o: MatchOutcome): string {
  if (o === 'OK') return 'text-emerald-700';
  if (o === 'VENDOR_BANK_CHANGE') return 'text-rose-700';
  return 'text-amber-700';
}
</script>

<template>
  <div v-if="props.summary" class="grid grid-cols-2 md:grid-cols-5 gap-3">
    <div class="rounded-lg bg-white border border-slate-200 px-4 py-3">
      <div class="text-xs text-slate-500 uppercase tracking-wide">Invoices</div>
      <div class="text-2xl font-semibold tabular-nums text-slate-900">
        {{ props.summary.total_invoices }}
      </div>
    </div>
    <div class="rounded-lg bg-white border border-slate-200 px-4 py-3">
      <div class="text-xs text-slate-500 uppercase tracking-wide">Matches</div>
      <div class="text-2xl font-semibold tabular-nums text-slate-900">
        {{ props.summary.total_matches }}
      </div>
    </div>
    <div
      v-for="o in _outcomeOrder.filter(x => (props.summary?.match_outcomes[x] ?? 0) > 0)"
      :key="o"
      class="rounded-lg bg-white border border-slate-200 px-4 py-3"
    >
      <div class="text-xs text-slate-500 uppercase tracking-wide">{{ o.replace(/_/g, ' ') }}</div>
      <div class="text-2xl font-semibold tabular-nums" :class="outcomeColor(o)">
        {{ props.summary.match_outcomes[o] ?? 0 }}
      </div>
    </div>
  </div>
  <div v-else class="text-sm text-slate-500 italic">Loading AP summary…</div>
</template>
