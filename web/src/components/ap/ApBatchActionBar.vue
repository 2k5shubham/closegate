<script setup lang="ts">
import { computed, ref } from 'vue';
import { apInvoiceApprove, apInvoiceMatch, type ApiError } from '../../api';
import type { ApBatchResult, ApInvoiceQueueItem, InvoiceState, MatchOutcome } from '../../types';
import { useSessionStore } from '../../stores/session';
import { fmtDecimalAmount } from '../../lib/format';

const props = defineProps<{
  selected: ApInvoiceQueueItem[];
}>();
const emit = defineEmits<{
  (e: 'clear'): void;
  (e: 'done', action: 'match' | 'approve', results: ApBatchResult[]): void;
}>();

const session = useSessionStore();

const action = ref<'match' | 'approve' | null>(null);
const rationale = ref('');
const submitting = ref(false);
const error = ref<string | null>(null);

const total = computed(() => props.selected.length);

const currencies = computed(() => new Set(props.selected.map(i => i.currency)));

// Currency totals — Decimal-strings summed as strings (use Number only for display).
const totalsByCurrency = computed(() => {
  const map: Record<string, number> = {};
  for (const inv of props.selected) {
    const n = Number(inv.total);
    if (isFinite(n)) map[inv.currency] = (map[inv.currency] ?? 0) + n;
  }
  return Object.entries(map);
});

const eligibleForApprove = computed(() =>
  props.selected.filter(
    i => i.latest_match?.outcome === 'OK' && i.state === 'RECEIVED',
  ),
);
const blockedForApprove = computed(() =>
  props.selected.length - eligibleForApprove.value.length,
);

function openMatch() {
  action.value = 'match';
  rationale.value = '';
  error.value = null;
}

function openApprove() {
  action.value = 'approve';
  rationale.value = '';
  error.value = null;
}

function cancel() {
  if (submitting.value) return;
  action.value = null;
  rationale.value = '';
  error.value = null;
}

async function submit() {
  if (!action.value) return;
  if (!session.sessionId) {
    error.value = 'No session — refresh to create one.';
    return;
  }
  if (action.value === 'approve' && rationale.value.trim().length === 0) {
    error.value = 'Rationale required for payment approval.';
    return;
  }

  submitting.value = true;
  error.value = null;
  const runAction = action.value;
  const sid = session.sessionId;
  const targets =
    runAction === 'approve' ? eligibleForApprove.value : props.selected;

  // Sequential — keeps audit ordering tight and respects SQLite single-writer.
  // Concurrent fan-out would just queue up at the writer anyway.
  const results: ApBatchResult[] = [];
  try {
    for (const inv of targets) {
      try {
        const raw =
          runAction === 'match'
            ? ((await apInvoiceMatch(inv.invoice_id, sid)) as Record<string, unknown>)
            : ((await apInvoiceApprove(inv.invoice_id, sid, rationale.value.trim())) as Record<string, unknown>);

        if (raw.requires_human_approval) {
          results.push({
            invoice_id: inv.invoice_id,
            ok: false,
            requires_human_approval: true,
            policy_violation: raw.policy_violation as ApBatchResult['policy_violation'],
          });
        } else if (raw.error) {
          results.push({
            invoice_id: inv.invoice_id,
            ok: false,
            error: String(raw.error),
          });
        } else if (runAction === 'match') {
          const match = (raw.match ?? {}) as Record<string, unknown>;
          results.push({
            invoice_id: inv.invoice_id,
            ok: true,
            outcome: typeof match.outcome === 'string'
              ? (match.outcome as MatchOutcome)
              : undefined,
          });
        } else {
          results.push({
            invoice_id: inv.invoice_id,
            ok: true,
            state: typeof raw.state === 'string' ? (raw.state as InvoiceState) : undefined,
          });
        }
      } catch (e: unknown) {
        results.push({
          invoice_id: inv.invoice_id,
          ok: false,
          error: (e as ApiError).error ?? 'request failed',
        });
      }
    }
    emit('done', runAction, results);
    action.value = null;
    rationale.value = '';
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <!-- Sticky action bar — only visible when items are selected and no modal is open. -->
  <div
    v-if="total > 0 && action === null"
    class="fixed bottom-0 inset-x-0 z-30 border-t border-slate-300 bg-white shadow-lg"
  >
    <div class="max-w-7xl mx-auto px-3 sm:px-4 lg:px-6 py-2 sm:py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 sm:gap-4">
      <div class="text-sm text-slate-800">
        <span class="font-semibold tabular-nums">{{ total }}</span> selected
        <span class="text-slate-500">
          ·
          <span v-for="([cur, sum], i) in totalsByCurrency" :key="cur">
            <span v-if="i > 0"> · </span>
            {{ fmtDecimalAmount(String(sum), cur) }}
          </span>
        </span>
        <span
          v-if="currencies.size > 1"
          class="ml-2 text-amber-700 text-xs uppercase tracking-wide"
        >
          ⚠ mixed currencies
        </span>
      </div>
      <div class="flex items-center gap-2 flex-wrap justify-end">
        <button
          class="text-xs text-slate-500 hover:text-slate-900 underline px-2 py-2 min-h-[40px]"
          @click="emit('clear')"
        >
          Clear
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50 min-h-[40px]"
          @click="openMatch"
        >
          Run match
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 min-h-[40px]"
          @click="openApprove"
          :disabled="eligibleForApprove.length === 0"
          :title="
            eligibleForApprove.length === 0
              ? 'No invoices eligible — only RECEIVED + OK-matched invoices can be approved for payment'
              : ''
          "
        >
          Approve for payment
          <span class="ml-1 opacity-80 text-xs">({{ eligibleForApprove.length }})</span>
        </button>
      </div>
    </div>
  </div>

  <!-- Confirm dialog for run-match or approve. -->
  <div
    v-if="action"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm"
    @click.self="cancel"
  >
    <div class="bg-white rounded-lg shadow-xl max-w-lg w-full max-h-[90vh] overflow-y-auto">
      <header class="px-5 py-4 border-b border-slate-200">
        <h2 class="text-lg font-semibold">
          {{ action === 'match' ? 'Run match on' : 'Approve for payment' }}
          {{ action === 'approve' ? eligibleForApprove.length : total }}
          invoice{{ (action === 'approve' ? eligibleForApprove.length : total) === 1 ? '' : 's' }}
        </h2>
        <div v-if="action === 'approve' && blockedForApprove > 0" class="text-xs text-amber-700 mt-0.5">
          ⚠ {{ blockedForApprove }} of {{ total }} selected are ineligible
          (need to be RECEIVED + matched OK) and will be skipped.
        </div>
      </header>

      <section v-if="action === 'approve'" class="px-5 py-4 space-y-2">
        <label class="text-sm text-slate-700">
          Rationale <span class="text-rose-600 ml-0.5">*</span>
        </label>
        <textarea
          v-model="rationale"
          rows="3"
          class="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          placeholder="Required — captured on every per-invoice audit row (e.g. 'Q2 close review verified')"
        ></textarea>
        <p class="text-xs text-slate-500">
          The gate evaluates each invoice independently: approver ≠ PO requestor
          is enforced per-invoice. Blocked items surface in the result.
        </p>
      </section>

      <section v-else class="px-5 py-4 text-sm text-slate-700">
        Run the deterministic three-way matcher (Invoice ↔ PO ↔ GR) for each
        selected invoice. Records a ThreeWayMatch with one of seven outcomes.
        T0 — no rationale required.
      </section>

      <section
        v-if="error"
        class="mx-5 mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900"
      >
        {{ error }}
      </section>

      <footer class="px-5 py-3 border-t border-slate-200 flex items-center justify-end gap-2 sticky bottom-0 bg-white">
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50 min-h-[40px]"
          @click="cancel"
          :disabled="submitting"
        >
          Cancel
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 min-h-[40px]"
          @click="submit"
          :disabled="submitting"
        >
          {{
            submitting
              ? `Processing ${action === 'approve' ? eligibleForApprove.length : total}…`
              : action === 'match'
                ? `Match ${total}`
                : `Approve ${eligibleForApprove.length}`
          }}
        </button>
      </footer>
    </div>
  </div>
</template>
