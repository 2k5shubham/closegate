<script setup lang="ts">
import { computed } from 'vue';
import type { Entry } from '../../types';
import { fmtAmount, fmtTs } from '../../lib/format';

const props = defineProps<{
  gl: Entry | null;
  sl: Entry[];
}>();

// Diffed sums (multi-to-one shows GL vs sum-of-SL).
const slTotal = computed(() => props.sl.reduce((acc, e) => acc + e.amount, 0));
const slCurrency = computed(() => props.sl[0]?.currency ?? props.gl?.currency ?? 'USD');
const amountDiff = computed(() =>
  props.gl ? Number((props.gl.amount - slTotal.value).toFixed(4)) : 0,
);
const amountMismatch = computed(() => Math.abs(amountDiff.value) > 0.0049);

const refMismatch = computed(() => {
  if (!props.gl || props.sl.length === 0) return false;
  const glRef = props.gl.reference || '';
  return !props.sl.every((s) => (s.reference || '') === glRef);
});

const counterpartyMismatch = computed(() => {
  if (!props.gl || props.sl.length === 0) return false;
  const cp = props.gl.counterparty || '';
  return !props.sl.every((s) => (s.counterparty || '') === cp);
});
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
    <!-- GL side -->
    <div class="rounded border border-slate-200 bg-slate-50 p-3">
      <div class="text-[10px] uppercase tracking-wide text-slate-500 mb-1">General Ledger</div>
      <div v-if="gl">
        <div class="font-mono text-xs text-slate-700">{{ gl.entry_id }}</div>
        <div
          class="text-xl font-semibold tabular-nums mt-1"
          :class="amountMismatch ? 'text-amber-700' : 'text-slate-900'"
        >
          {{ fmtAmount(gl.amount, gl.currency) }}
        </div>
        <dl class="mt-2 space-y-0.5 text-xs">
          <div class="flex justify-between gap-2">
            <dt class="text-slate-500">account</dt>
            <dd class="text-slate-800">{{ gl.account_code }}</dd>
          </div>
          <div class="flex justify-between gap-2">
            <dt class="text-slate-500">reference</dt>
            <dd
              class="text-slate-800 font-mono"
              :class="refMismatch && 'text-amber-700'"
            >
              {{ gl.reference || '—' }}
            </dd>
          </div>
          <div class="flex justify-between gap-2">
            <dt class="text-slate-500">counterparty</dt>
            <dd :class="counterpartyMismatch && 'text-amber-700'">
              {{ gl.counterparty || '—' }}
            </dd>
          </div>
          <div class="flex justify-between gap-2">
            <dt class="text-slate-500">ts</dt>
            <dd class="text-slate-800">{{ fmtTs(gl.ts) }}</dd>
          </div>
        </dl>
      </div>
      <div v-else class="text-xs text-slate-400">No GL entry</div>
    </div>

    <!-- SL side (one or more) -->
    <div class="rounded border border-slate-200 bg-slate-50 p-3">
      <div class="text-[10px] uppercase tracking-wide text-slate-500 mb-1">
        Sub-Ledger / Bank
        <span v-if="sl.length > 1">({{ sl.length }} parts)</span>
      </div>
      <div v-if="sl.length === 0" class="text-xs text-slate-400">No SL match</div>
      <template v-else>
        <div
          class="text-xl font-semibold tabular-nums"
          :class="amountMismatch ? 'text-amber-700' : 'text-slate-900'"
        >
          {{ fmtAmount(slTotal, slCurrency) }}
          <span v-if="amountMismatch" class="text-xs font-normal ml-1">
            (Δ {{ fmtAmount(amountDiff, slCurrency) }})
          </span>
        </div>
        <ul class="mt-2 space-y-1.5">
          <li
            v-for="s in sl"
            :key="s.entry_id"
            class="text-xs border-t border-slate-200 pt-1.5 first:border-t-0 first:pt-0"
          >
            <div class="flex justify-between gap-2">
              <span class="font-mono text-slate-700">{{ s.entry_id }}</span>
              <span class="tabular-nums text-slate-800">
                {{ fmtAmount(s.amount, s.currency) }}
              </span>
            </div>
            <div class="flex justify-between gap-2 text-slate-500 mt-0.5">
              <span class="font-mono">{{ s.reference || '—' }}</span>
              <span>{{ fmtTs(s.ts) }}</span>
            </div>
          </li>
        </ul>
      </template>
    </div>
  </div>
  <!-- Plain-language summary for finance audience -->
  <div v-if="gl && sl.length" class="mt-2 text-xs text-slate-600">
    <span v-if="amountMismatch && Math.abs(amountDiff) < 5">
      ${{ Math.abs(amountDiff).toFixed(2) }} difference — likely a bank fee.
    </span>
    <span v-else-if="amountMismatch">
      ${{ Math.abs(amountDiff).toFixed(2) }} discrepancy — investigate before approving.
    </span>
    <span v-else-if="!amountMismatch">Amounts match exactly.</span>
  </div>
</template>
