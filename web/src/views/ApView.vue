<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { getApInvoice, getApInvoices, getApSummary, type ApiError } from '../api';
import type {
  ApBatchResult,
  ApInvoiceDetail,
  ApInvoiceQueueItem,
  ApInvoicesResponse,
  ApSummary,
} from '../types';
import ApInvoiceQueue from '../components/ap/ApInvoiceQueue.vue';
import ApKpiStrip from '../components/ap/ApKpiStrip.vue';
import ApSummaryStrip from '../components/ap/ApSummaryStrip.vue';
import ApThreeWayDiff from '../components/ap/ApThreeWayDiff.vue';
import ApBatchActionBar from '../components/ap/ApBatchActionBar.vue';
import ApBatchResultModal from '../components/ap/ApBatchResultModal.vue';
import ApEntityBreakdown from '../components/ap/ApEntityBreakdown.vue';

const summary = ref<ApSummary | null>(null);
const invoices = ref<ApInvoicesResponse | null>(null);
const selectedInvoiceId = ref<string | null>(null);
const detail = ref<ApInvoiceDetail | null>(null);
const loadError = ref<string | null>(null);

// M3 batch flow ------------------------------------------------------------
const multiSelectedIds = ref<Set<string>>(new Set());
const batchResultOpen = ref(false);
const batchResults = ref<ApBatchResult[]>([]);
const batchAction = ref<'match' | 'approve'>('match');

const selectedInvoices = computed<ApInvoiceQueueItem[]>(() =>
  (invoices.value?.items ?? []).filter(i => multiSelectedIds.value.has(i.invoice_id)),
);

function toggleMulti(invoiceId: string, on: boolean) {
  if (on) multiSelectedIds.value.add(invoiceId);
  else multiSelectedIds.value.delete(invoiceId);
  multiSelectedIds.value = new Set(multiSelectedIds.value);
}

function toggleAll() {
  const items = invoices.value?.items ?? [];
  const allSelected = items.length > 0 && items.every(i => multiSelectedIds.value.has(i.invoice_id));
  if (allSelected) {
    multiSelectedIds.value = new Set();
  } else {
    multiSelectedIds.value = new Set(items.map(i => i.invoice_id));
  }
}

function clearMulti() {
  multiSelectedIds.value = new Set();
}

async function onBatchDone(action: 'match' | 'approve', results: ApBatchResult[]) {
  batchAction.value = action;
  batchResults.value = results;
  batchResultOpen.value = true;
  // Clear only the successful items; keep failed ones so the operator can re-act.
  const stillSelected = new Set(results.filter(r => !r.ok).map(r => r.invoice_id));
  multiSelectedIds.value = stillSelected;
  // Refresh queue + summary so the new states/outcomes show up.
  await refreshAll();
  // If the currently-open detail panel was in the batch, re-fetch it.
  if (selectedInvoiceId.value && results.some(r => r.invoice_id === selectedInvoiceId.value)) {
    await loadDetail(selectedInvoiceId.value);
  }
}

async function refreshAll() {
  try {
    loadError.value = null;
    const [s, list] = await Promise.all([getApSummary(), getApInvoices()]);
    summary.value = s;
    invoices.value = list;
    // Auto-select the first non-OK invoice if nothing is selected.
    if (!selectedInvoiceId.value && list.items.length > 0) {
      const firstAnomaly = list.items.find(
        i => i.latest_match && i.latest_match.outcome !== 'OK',
      );
      selectedInvoiceId.value = (firstAnomaly ?? list.items[0]).invoice_id;
    }
  } catch (e) {
    const err = e as ApiError;
    loadError.value = err.error || 'Failed to load AP data';
  }
}

async function loadDetail(invoiceId: string | null) {
  if (!invoiceId) {
    detail.value = null;
    return;
  }
  try {
    detail.value = await getApInvoice(invoiceId);
  } catch (e) {
    const err = e as ApiError;
    detail.value = { error: err.error } as ApInvoiceDetail;
  }
}

watch(selectedInvoiceId, id => loadDetail(id), { immediate: false });

onMounted(refreshAll);
</script>

<template>
  <div class="px-3 sm:px-4 lg:px-6 py-4 space-y-4">
    <div class="flex items-baseline justify-between gap-2 flex-wrap">
      <h2 class="text-base sm:text-lg font-semibold text-slate-900">
        AP 3-way match
        <span class="text-xs font-normal text-slate-500 ml-2">M3 alpha · workflow</span>
      </h2>
      <button
        class="text-xs px-3 py-2 sm:py-1 rounded bg-white border border-slate-200 hover:bg-slate-50 min-h-[40px] sm:min-h-0"
        @click="refreshAll"
      >
        Refresh
      </button>
    </div>

    <div
      v-if="loadError"
      class="rounded-md border border-rose-300 bg-rose-50 px-3 py-2 text-sm text-rose-900"
    >
      {{ loadError }}
      <div class="text-xs mt-1 text-rose-700">
        If the AP database is empty, run
        <code class="font-mono bg-rose-100 px-1">closegate-engine ap seed</code>
        from the engine host.
      </div>
    </div>

    <ApKpiStrip />
    <ApSummaryStrip :summary="summary" />
    <ApEntityBreakdown :invoices="invoices?.items ?? []" />

    <div class="grid grid-cols-12 gap-4">
      <div class="col-span-12 md:col-span-5 lg:col-span-4">
        <ApInvoiceQueue
          :items="invoices?.items ?? []"
          :selected-invoice-id="selectedInvoiceId"
          :multi-selected-ids="multiSelectedIds"
          @select="(id: string) => (selectedInvoiceId = id)"
          @toggle-multi="toggleMulti"
          @toggle-all="toggleAll"
        />
      </div>
      <div class="col-span-12 md:col-span-7 lg:col-span-8">
        <ApThreeWayDiff :detail="detail" />
      </div>
    </div>

    <ApBatchActionBar
      :selected="selectedInvoices"
      @clear="clearMulti"
      @done="onBatchDone"
    />
    <ApBatchResultModal
      :open="batchResultOpen"
      :results="batchResults"
      :action="batchAction"
      @close="batchResultOpen = false"
    />
  </div>
</template>
