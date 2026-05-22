<script setup lang="ts">
import { computed, ref } from 'vue';
import { useReconStore, type BatchResultEntry } from '../../stores/recon';
import { fmtUsd } from '../../lib/format';

const recon = useReconStore();

const action = ref<'confirm' | 'reject' | null>(null);
const rationale = ref('');
const submitting = ref(false);
const error = ref<string | null>(null);

const emit = defineEmits<{
  (e: 'done', action: 'confirm' | 'reject', results: BatchResultEntry[]): void;
}>();

const total = computed(() => recon.selectedIds.size);
const totalAmount = computed(() =>
  recon.selectedMatches.reduce((sum, m) => sum + m.amount_usd, 0),
);
const aboveCount = computed(() => recon.selectedAboveThresholdCount);

const rationaleRequired = computed(
  () => action.value === 'reject' || aboveCount.value > 0,
);

function openConfirm() {
  action.value = 'confirm';
  rationale.value = '';
  error.value = null;
}

function openReject() {
  action.value = 'reject';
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
  if (rationaleRequired.value && rationale.value.trim().length === 0) {
    error.value =
      action.value === 'reject'
        ? 'Rationale required for rejection.'
        : 'Rationale required — selection contains at least one match above materiality.';
    return;
  }
  submitting.value = true;
  error.value = null;
  const runAction = action.value;
  try {
    const results = await recon.runBatch(runAction, rationale.value);
    emit('done', runAction, results);
    // runBatch already clears successful selections; close the modal.
    action.value = null;
    rationale.value = '';
  } catch (e: unknown) {
    error.value = (e as { error?: string }).error ?? 'batch request failed';
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <!-- Sticky action bar when items are selected. z-30 keeps it under the chat
       drawer (z-40) and the approval modal (z-50). -->
  <div
    v-if="total > 0 && action === null"
    class="fixed bottom-0 inset-x-0 z-30 border-t border-slate-300 bg-white shadow-lg"
  >
    <div class="max-w-7xl mx-auto px-3 sm:px-4 lg:px-6 py-2 sm:py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 sm:gap-4">
      <div class="text-sm text-slate-800">
        <span class="font-semibold tabular-nums">{{ total }}</span> selected
        <span class="text-slate-500"> · {{ fmtUsd(totalAmount, { compact: true }) }} total </span>
        <span
          v-if="aboveCount > 0"
          class="ml-2 text-amber-700 text-xs uppercase tracking-wide"
        >
          ⚠ {{ aboveCount }} above materiality
        </span>
      </div>
      <div class="flex items-center gap-2 flex-wrap justify-end">
        <button
          class="text-xs text-slate-500 hover:text-slate-900 underline px-2 py-2 min-h-[40px]"
          @click="recon.clearSelection()"
        >
          Clear
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm border border-slate-300 text-rose-700 hover:bg-rose-50 min-h-[40px]"
          @click="openReject"
        >
          Reject all
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 min-h-[40px]"
          @click="openConfirm"
        >
          Approve all
        </button>
      </div>
    </div>
  </div>

  <!-- Rationale prompt overlay when an action is selected. -->
  <div
    v-if="action"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm"
    @click.self="cancel"
  >
    <div class="bg-white rounded-lg shadow-xl max-w-lg w-full max-h-[90vh] overflow-y-auto">
      <header class="px-5 py-4 border-b border-slate-200">
        <h2 class="text-lg font-semibold">
          {{ action === 'confirm' ? 'Approve' : 'Reject' }}
          {{ total }} match{{ total === 1 ? '' : 'es' }}
        </h2>
        <div class="text-xs text-slate-500 mt-0.5">
          Total {{ fmtUsd(totalAmount, { compact: true }) }} ·
          {{ aboveCount }} above materiality
        </div>
      </header>

      <section class="px-5 py-4 space-y-2">
        <label class="text-sm text-slate-700">
          Rationale
          <span v-if="rationaleRequired" class="text-rose-600 ml-0.5">*</span>
        </label>
        <textarea
          v-model="rationale"
          rows="3"
          class="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          :placeholder="
            action === 'reject'
              ? 'Why are you rejecting these? (e.g. duplicate postings, wrong counterparty…)'
              : aboveCount > 0
                ? 'Required — selection includes above-materiality matches.'
                : 'Optional — context for audit review'
          "
        ></textarea>
        <p class="text-xs text-slate-500">
          Captured on every match's audit row. The gate evaluates each match
          independently; SoD / materiality blocks surface per-match in the result.
        </p>
      </section>

      <section
        v-if="error"
        class="mx-5 mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900"
      >
        {{ error }}
      </section>

      <footer class="px-5 py-3 border-t border-slate-200 flex items-center justify-end gap-2">
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50 min-h-[40px]"
          @click="cancel"
          :disabled="submitting"
        >
          Cancel
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium text-white disabled:opacity-50 min-h-[40px]"
          :class="action === 'reject' ? 'bg-rose-700 hover:bg-rose-600' : 'bg-slate-900 hover:bg-slate-800'"
          @click="submit"
          :disabled="submitting"
        >
          {{
            submitting
              ? `Processing ${total}…`
              : action === 'reject'
                ? `Reject ${total}`
                : `Approve ${total}`
          }}
        </button>
      </footer>
    </div>
  </div>
</template>
