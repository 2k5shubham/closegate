<script setup lang="ts">
import { computed } from 'vue';
import type { ApBatchResult, MatchOutcome } from '../../types';

const props = defineProps<{
  open: boolean;
  results: ApBatchResult[];
  action: 'match' | 'approve';
}>();

const emit = defineEmits<{ (e: 'close'): void }>();

const counts = computed(() => {
  let ok = 0;
  let blocked = 0;
  let needsHitl = 0;
  let errored = 0;
  for (const r of props.results) {
    if (r.ok) ok++;
    else if (r.requires_human_approval) needsHitl++;
    else if (r.policy_violation) blocked++;
    else errored++;
  }
  return { ok, blocked, needsHitl, errored };
});

// For the match action we also break down by outcome.
const outcomeCounts = computed(() => {
  if (props.action !== 'match') return null;
  const map: Partial<Record<MatchOutcome, number>> = {};
  for (const r of props.results) {
    if (r.ok && r.outcome) map[r.outcome] = (map[r.outcome] ?? 0) + 1;
  }
  return map;
});

const failures = computed(() => props.results.filter(r => !r.ok));

function outcomeBadgeClass(o: MatchOutcome): string {
  if (o === 'OK') return 'bg-emerald-100 text-emerald-800';
  if (o === 'VENDOR_BANK_CHANGE') return 'bg-rose-100 text-rose-800 ring-1 ring-rose-300';
  return 'bg-amber-100 text-amber-800';
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm"
    @click.self="emit('close')"
  >
    <div class="bg-white rounded-lg shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
      <header class="px-5 py-4 border-b border-slate-200">
        <h2 class="text-lg font-semibold">
          Batch {{ action === 'match' ? 'match' : 'payment approval' }} result
        </h2>
        <div class="text-xs text-slate-500 mt-0.5">
          {{ results.length }} invoice{{ results.length === 1 ? '' : 's' }} processed
        </div>
      </header>

      <section class="px-5 py-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="rounded-md bg-emerald-50 border border-emerald-200 px-3 py-2">
          <div class="text-xs uppercase tracking-wide text-emerald-700">OK</div>
          <div class="text-2xl font-semibold tabular-nums text-emerald-900">{{ counts.ok }}</div>
        </div>
        <div
          v-if="counts.needsHitl > 0"
          class="rounded-md bg-amber-50 border border-amber-200 px-3 py-2"
        >
          <div class="text-xs uppercase tracking-wide text-amber-700">Needs HITL</div>
          <div class="text-2xl font-semibold tabular-nums text-amber-900">{{ counts.needsHitl }}</div>
        </div>
        <div
          v-if="counts.blocked > 0"
          class="rounded-md bg-rose-50 border border-rose-200 px-3 py-2"
        >
          <div class="text-xs uppercase tracking-wide text-rose-700">Blocked</div>
          <div class="text-2xl font-semibold tabular-nums text-rose-900">{{ counts.blocked }}</div>
        </div>
        <div
          v-if="counts.errored > 0"
          class="rounded-md bg-slate-100 border border-slate-300 px-3 py-2"
        >
          <div class="text-xs uppercase tracking-wide text-slate-700">Errored</div>
          <div class="text-2xl font-semibold tabular-nums text-slate-900">{{ counts.errored }}</div>
        </div>
      </section>

      <section
        v-if="action === 'match' && outcomeCounts && counts.ok > 0"
        class="px-5 py-3 border-t border-slate-200"
      >
        <div class="text-xs uppercase tracking-wide text-slate-500 font-semibold mb-2">
          Match outcomes
        </div>
        <div class="flex flex-wrap gap-2">
          <span
            v-for="(n, outcome) in outcomeCounts"
            :key="outcome"
            class="inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-semibold"
            :class="outcomeBadgeClass(outcome)"
          >
            {{ outcome.replace(/_/g, ' ').toLowerCase() }}
            <span class="tabular-nums opacity-80">· {{ n }}</span>
          </span>
        </div>
      </section>

      <section v-if="failures.length > 0" class="px-5 py-3 border-t border-slate-200">
        <div class="text-xs uppercase tracking-wide text-slate-500 font-semibold mb-2">
          Failed items
        </div>
        <ul class="space-y-2">
          <li
            v-for="r in failures"
            :key="r.invoice_id"
            class="rounded-md border px-3 py-2 text-xs"
            :class="
              r.requires_human_approval
                ? 'bg-amber-50 border-amber-200'
                : r.policy_violation
                  ? 'bg-rose-50 border-rose-200'
                  : 'bg-slate-50 border-slate-200'
            "
          >
            <div class="font-mono text-slate-700">{{ r.invoice_id }}</div>
            <div v-if="r.requires_human_approval" class="mt-1 text-amber-900">
              Requires distinct-actor approval — re-open the invoice individually.
            </div>
            <div v-if="r.policy_violation" class="mt-1">
              <div class="font-medium text-rose-900">{{ r.policy_violation.reason }}</div>
              <div class="text-rose-800">{{ r.policy_violation.rule_text }}</div>
              <div class="font-mono text-rose-600 mt-1 text-[10px]">{{ r.policy_violation.rule_source }}</div>
              <div v-if="r.policy_violation.blocked_actor" class="font-mono text-rose-700 mt-1 text-[10px]">
                blocked actor: {{ r.policy_violation.blocked_actor }}
              </div>
            </div>
            <div v-else-if="r.error" class="mt-1 text-slate-700">{{ r.error }}</div>
          </li>
        </ul>
      </section>

      <footer class="px-5 py-3 border-t border-slate-200 flex justify-end sticky bottom-0 bg-white">
        <button
          class="px-3 py-2 sm:py-1.5 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 min-h-[40px]"
          @click="emit('close')"
        >
          Done
        </button>
      </footer>
    </div>
  </div>
</template>
