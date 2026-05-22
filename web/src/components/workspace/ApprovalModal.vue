<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import type { Match, MatchDetail, PolicyViolation } from '../../types';
import { useReconStore } from '../../stores/recon';
import { fmtUsd } from '../../lib/format';
import EntryDiff from './EntryDiff.vue';

const props = defineProps<{
  open: boolean;
  match: Match | null;
  action: 'confirm' | 'reject';
  // Optional pre-supplied policy_violation envelope (e.g. from a chat reply).
  envelopeReason?: PolicyViolation;
}>();
const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'done'): void;
}>();

const recon = useReconStore();

const rationale = ref('');
const submitting = ref(false);
const error = ref<string | null>(null);
const violation = ref<PolicyViolation | null>(null);

const detail = computed<MatchDetail | null>(() =>
  props.match ? recon.proposedDetail.get(props.match.id) ?? null : null,
);

const isReject = computed(() => props.action === 'reject');
const aboveThreshold = computed(
  () => !!props.match && props.match.amount_usd > recon.materialityThreshold,
);
const rationaleRequired = computed(() => isReject.value || aboveThreshold.value);

const title = computed(() =>
  isReject.value ? 'Reject proposed match' : 'Confirm proposed match',
);

watch(
  () => props.open,
  async (v) => {
    if (v && props.match) {
      rationale.value = '';
      error.value = null;
      violation.value = props.envelopeReason ?? null;
      submitting.value = false;
      await recon.loadProposedDetail(props.match.id);
    }
  },
  { immediate: true },
);

async function submit() {
  if (!props.match) return;
  if (rationaleRequired.value && rationale.value.trim().length === 0) {
    error.value = 'Rationale is required for this action.';
    return;
  }
  submitting.value = true;
  error.value = null;
  violation.value = null;
  try {
    if (isReject.value) {
      await recon.reject(props.match.id, rationale.value);
    } else {
      await recon.confirm(props.match.id, rationale.value);
    }
    emit('done');
    emit('close');
  } catch (e: unknown) {
    const errText = (e as { error?: string }).error;
    if (errText) {
      // Try to surface the verbatim policy violation if it came back as JSON.
      try {
        const parsed = JSON.parse(errText);
        if (parsed?.policy_violation) {
          violation.value = parsed.policy_violation;
          error.value = null;
          return;
        }
        if (parsed?.detail?.policy_violation) {
          violation.value = parsed.detail.policy_violation;
          error.value = null;
          return;
        }
      } catch {
        // not JSON
      }
      error.value = errText;
    } else {
      error.value = 'request failed';
    }
  } finally {
    submitting.value = false;
  }
}

function close() {
  if (submitting.value) return;
  emit('close');
}
</script>

<template>
  <div
    v-if="open && match"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm"
    @click.self="close"
  >
    <div class="bg-white rounded-lg shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
      <header class="px-4 sm:px-5 py-3 sm:py-4 border-b border-slate-200 flex items-start justify-between gap-3 flex-wrap sm:flex-nowrap">
        <div class="min-w-0">
          <h2 class="text-base sm:text-lg font-semibold">{{ title }}</h2>
          <div class="text-xs text-slate-500 mt-0.5 font-mono truncate">{{ match.id }}</div>
        </div>
        <div class="text-right shrink-0">
          <div
            class="text-xl sm:text-2xl font-semibold tabular-nums"
            :class="aboveThreshold ? 'text-amber-700' : 'text-slate-900'"
          >
            {{ fmtUsd(match.amount_usd) }}
          </div>
          <div v-if="aboveThreshold" class="text-[10px] text-amber-700 uppercase tracking-wide">
            Above materiality threshold
          </div>
        </div>
      </header>

      <section class="px-5 py-4">
        <EntryDiff v-if="detail" :gl="detail.gl" :sl="detail.sl" />
        <div v-else class="text-sm text-slate-500 py-2">Loading entry detail…</div>
      </section>

      <section class="px-5 py-4 border-t border-slate-200">
        <label class="text-sm text-slate-700">
          Rationale
          <span v-if="rationaleRequired" class="text-rose-600 ml-0.5">*</span>
        </label>
        <textarea
          v-model="rationale"
          rows="3"
          class="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          :placeholder="
            isReject
              ? 'Why is this match incorrect? (e.g. wrong counterparty, duplicate posting…)'
              : aboveThreshold
                ? 'Required for confirmations above materiality. e.g. month-end review verified, treasurer signed-off…'
                : 'Optional — context for future audit review'
          "
        ></textarea>
        <p class="mt-1 text-xs text-slate-500">
          Captured to the audit trail per
          <code class="bg-slate-100 px-1 rounded">pe-brief.md#/required-hitl-controls/override-logging</code>.
        </p>
      </section>

      <section
        v-if="violation"
        class="mx-5 mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm"
      >
        <div class="text-rose-900 font-medium">{{ violation.reason }}</div>
        <div class="text-rose-800 mt-1">{{ violation.rule_text }}</div>
        <div class="text-rose-600 text-xs mt-2 font-mono">{{ violation.rule_source }}</div>
      </section>

      <section
        v-if="error"
        class="mx-5 mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900"
      >
        {{ error }}
      </section>

      <footer class="px-4 sm:px-5 py-3 border-t border-slate-200 flex items-center justify-end gap-2 sticky bottom-0 bg-white">
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50 min-h-[40px]"
          @click="close"
          :disabled="submitting"
        >
          Cancel
        </button>
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium text-white disabled:opacity-50 min-h-[40px]"
          :class="isReject ? 'bg-rose-700 hover:bg-rose-600' : 'bg-slate-900 hover:bg-slate-800'"
          @click="submit"
          :disabled="submitting"
        >
          {{ submitting ? 'Submitting…' : isReject ? 'Reject match' : 'Confirm match' }}
        </button>
      </footer>
    </div>
  </div>
</template>
