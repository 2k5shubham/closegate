<script setup lang="ts">
import { computed } from 'vue';
import type { ApInvoiceQueueItem, MatchOutcome } from '../../types';
import { fmtDecimalAmount, fmtTs } from '../../lib/format';

const props = defineProps<{
  items: ApInvoiceQueueItem[];
  selectedInvoiceId: string | null;
  multiSelectedIds: Set<string>;
}>();

const emit = defineEmits<{
  (e: 'select', invoiceId: string): void;
  (e: 'toggle-multi', invoiceId: string, on: boolean): void;
  (e: 'toggle-all'): void;
}>();

// Sort: non-OK outcomes first (most actionable), then by received_at desc.
const sorted = computed(() => {
  const isAction = (item: ApInvoiceQueueItem): number => {
    if (!item.latest_match) return 1;             // un-matched yet — moderate priority
    if (item.latest_match.outcome === 'OK') return 2;  // clean — lowest
    return 0;                                          // anomaly — top
  };
  return [...props.items].sort((a, b) => {
    const aPri = isAction(a);
    const bPri = isAction(b);
    if (aPri !== bPri) return aPri - bPri;
    return b.received_at.localeCompare(a.received_at);
  });
});

function outcomeBadgeClass(o: MatchOutcome | undefined): string {
  if (!o) return 'bg-slate-100 text-slate-600';
  if (o === 'OK') return 'bg-emerald-100 text-emerald-800';
  if (o === 'VENDOR_BANK_CHANGE') return 'bg-rose-100 text-rose-800 ring-1 ring-rose-300';
  return 'bg-amber-100 text-amber-800';
}

function outcomeLabel(item: ApInvoiceQueueItem): string {
  if (!item.latest_match) return 'unmatched';
  return item.latest_match.outcome.replace(/_/g, ' ').toLowerCase();
}
</script>

<template>
  <div class="rounded-lg border border-slate-200 bg-white overflow-hidden">
    <div class="px-4 py-2 border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600 uppercase tracking-wide flex items-center justify-between">
      <span>Invoice queue ({{ sorted.length }})</span>
      <button
        v-if="sorted.length > 0"
        class="text-[10px] normal-case font-normal text-slate-600 hover:text-slate-900 underline"
        @click="emit('toggle-all')"
      >
        {{ sorted.every(i => multiSelectedIds.has(i.invoice_id)) ? 'Deselect all' : 'Select all' }}
      </button>
    </div>
    <div v-if="sorted.length === 0" class="px-4 py-6 text-sm text-slate-500 italic">
      No invoices loaded — run <code class="font-mono">closegate-engine ap seed</code>.
    </div>
    <ul v-else class="divide-y divide-slate-100">
      <li
        v-for="item in sorted"
        :key="item.invoice_id"
        :class="[
          'px-3 sm:px-4 py-3 cursor-pointer transition flex items-start gap-3 min-h-[56px]',
          props.selectedInvoiceId === item.invoice_id
            ? 'bg-slate-100'
            : 'hover:bg-slate-50',
        ]"
        @click="emit('select', item.invoice_id)"
      >
        <input
          type="checkbox"
          class="mt-1 cursor-pointer w-5 h-5 shrink-0"
          :checked="multiSelectedIds.has(item.invoice_id)"
          @click.stop
          @change="(ev) => emit('toggle-multi', item.invoice_id, (ev.target as HTMLInputElement).checked)"
        />
        <div class="flex-1 min-w-0">
        <div class="flex items-baseline justify-between gap-3">
          <div class="min-w-0">
            <div class="text-sm font-mono font-medium text-slate-900 truncate">
              {{ item.invoice_number }}
            </div>
            <div class="text-xs text-slate-500 truncate">
              {{ item.vendor_name }} · PO {{ item.po_id ?? '—' }}
            </div>
          </div>
          <div class="text-right shrink-0">
            <div class="text-sm font-medium tabular-nums text-slate-900">
              {{ fmtDecimalAmount(item.total, item.currency) }}
            </div>
            <div class="text-xs text-slate-500">
              {{ fmtTs(item.received_at) }}
            </div>
          </div>
        </div>
        <div class="mt-1.5 flex items-center gap-2">
          <span
            class="inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide"
            :class="outcomeBadgeClass(item.latest_match?.outcome)"
          >
            {{ outcomeLabel(item) }}
          </span>
          <span class="text-[10px] uppercase tracking-wide text-slate-500">
            state: {{ item.state.toLowerCase().replace(/_/g, ' ') }}
          </span>
        </div>
        </div>
      </li>
    </ul>
  </div>
</template>
