<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import * as api from '../../api';
import type { Entry, Match, MatchState } from '../../types';
import { fmtAmount, fmtTs } from '../../lib/format';

type Tab = 'entries' | 'matches';

const tab = ref<Tab>('entries');
const matchState = ref<MatchState>('PROPOSED_MATCH');
const matchStates: MatchState[] = ['PROPOSED_MATCH', 'CONFIRMED', 'REJECTED', 'EXCEPTION'];

// Entries.
const entries = ref<Entry[]>([]);
const entriesTotal = ref(0);
const entriesOffset = ref(0);
const entriesNext = ref<number | null>(null);
const entriesLoading = ref(false);

// Matches.
const matches = ref<Match[]>([]);
const matchesTotal = ref(0);
const matchesLoading = ref(false);

const stateClass: Record<string, string> = {
  UNMATCHED: 'bg-slate-100 text-slate-700',
  PROPOSED_MATCH: 'bg-amber-100 text-amber-800',
  CONFIRMED: 'bg-emerald-100 text-emerald-800',
  REJECTED: 'bg-rose-100 text-rose-800',
  EXCEPTION: 'bg-rose-200 text-rose-900',
};

async function loadEntries(off = 0) {
  entriesLoading.value = true;
  try {
    const r = await api.getEntries(off);
    entries.value = r.items;
    entriesTotal.value = r.total;
    entriesOffset.value = r.offset;
    entriesNext.value = r.next_offset;
  } finally {
    entriesLoading.value = false;
  }
}

async function loadMatches(state: MatchState) {
  matchesLoading.value = true;
  try {
    const r = await api.getMatchesByState(state);
    matches.value = r.items;
    matchesTotal.value = r.total;
  } finally {
    matchesLoading.value = false;
  }
}

watch(matchState, (s) => loadMatches(s));

onMounted(() => {
  loadEntries();
  loadMatches(matchState.value);
});

const entriesPageInfo = computed(() => {
  const start = entriesOffset.value + 1;
  const end = entriesOffset.value + entries.value.length;
  return `${start}–${end} of ${entriesTotal.value}`;
});
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
      <h2 class="font-medium text-slate-900">Raw state</h2>
      <div class="ml-3 flex bg-slate-100 rounded p-0.5 text-xs">
        <button
          class="px-3 py-1 rounded"
          :class="tab === 'entries' ? 'bg-white shadow-sm font-medium' : 'text-slate-600'"
          @click="tab = 'entries'"
        >
          Entries
        </button>
        <button
          class="px-3 py-1 rounded"
          :class="tab === 'matches' ? 'bg-white shadow-sm font-medium' : 'text-slate-600'"
          @click="tab = 'matches'"
        >
          Matches
        </button>
      </div>
    </header>

    <!-- Entries -->
    <div v-show="tab === 'entries'">
      <div class="px-4 py-2 border-b border-slate-100 flex items-center justify-between text-xs text-slate-500">
        <span v-if="entries.length">{{ entriesPageInfo }}</span>
        <span v-else>—</span>
        <div class="flex gap-2">
          <button
            class="px-2 py-1 border border-slate-300 rounded disabled:opacity-50"
            :disabled="entriesOffset === 0 || entriesLoading"
            @click="loadEntries(Math.max(0, entriesOffset - 50))"
          >
            ← Prev
          </button>
          <button
            class="px-2 py-1 border border-slate-300 rounded disabled:opacity-50"
            :disabled="entriesNext === null || entriesLoading"
            @click="loadEntries(entriesNext!)"
          >
            Next →
          </button>
        </div>
      </div>
      <div class="overflow-x-auto">
        <table class="min-w-full text-xs">
          <thead class="bg-slate-50 text-slate-500 uppercase tracking-wide">
            <tr>
              <th class="px-3 py-2 text-left">entry_id</th>
              <th class="px-3 py-2 text-left">side</th>
              <th class="px-3 py-2 text-left">account</th>
              <th class="px-3 py-2 text-right">amount</th>
              <th class="px-3 py-2 text-left">currency</th>
              <th class="px-3 py-2 text-left">reference</th>
              <th class="px-3 py-2 text-left">ts</th>
              <th class="px-3 py-2 text-left">state</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="e in entries" :key="e.entry_id" class="hover:bg-slate-50">
              <td class="px-3 py-1 font-mono text-slate-700">{{ e.entry_id }}</td>
              <td class="px-3 py-1">{{ e.side }}</td>
              <td class="px-3 py-1">{{ e.account_code }}</td>
              <td class="px-3 py-1 text-right tabular-nums">{{ fmtAmount(e.amount, e.currency) }}</td>
              <td class="px-3 py-1">{{ e.currency }}</td>
              <td class="px-3 py-1 font-mono text-slate-500">{{ e.reference ?? '—' }}</td>
              <td class="px-3 py-1 tabular-nums">{{ fmtTs(e.ts) }}</td>
              <td class="px-3 py-1">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold" :class="stateClass[e.state]">
                  {{ e.state }}
                </span>
              </td>
            </tr>
            <tr v-if="entries.length === 0">
              <td colspan="8" class="px-3 py-6 text-center text-slate-500">
                {{ entriesLoading ? 'Loading…' : 'No entries.' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Matches -->
    <div v-show="tab === 'matches'">
      <div class="px-4 py-2 border-b border-slate-100 flex items-center gap-3 text-xs">
        <span class="text-slate-500">state:</span>
        <select
          v-model="matchState"
          class="border border-slate-300 rounded px-2 py-1 text-xs"
        >
          <option v-for="s in matchStates" :key="s" :value="s">{{ s }}</option>
        </select>
        <span class="text-slate-500">{{ matchesTotal }} matches</span>
      </div>
      <div class="overflow-x-auto">
        <table class="min-w-full text-xs">
          <thead class="bg-slate-50 text-slate-500 uppercase tracking-wide">
            <tr>
              <th class="px-3 py-2 text-left">id</th>
              <th class="px-3 py-2 text-left">type</th>
              <th class="px-3 py-2 text-left">source</th>
              <th class="px-3 py-2 text-left">gl</th>
              <th class="px-3 py-2 text-left">sl</th>
              <th class="px-3 py-2 text-right">amount_usd</th>
              <th class="px-3 py-2 text-right">diff</th>
              <th class="px-3 py-2 text-left">proposed_by</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="m in matches" :key="m.id" class="hover:bg-slate-50">
              <td class="px-3 py-1 font-mono text-slate-700">{{ m.id }}</td>
              <td class="px-3 py-1">{{ m.match_type }}</td>
              <td class="px-3 py-1">{{ m.source }}</td>
              <td class="px-3 py-1 font-mono text-slate-500">{{ m.gl_entry_id }}</td>
              <td class="px-3 py-1 font-mono text-slate-500 truncate max-w-xs">
                {{ m.sl_entry_ids.join(', ') }}
              </td>
              <td class="px-3 py-1 text-right tabular-nums">${{ m.amount_usd.toFixed(2) }}</td>
              <td class="px-3 py-1 text-right tabular-nums">{{ m.amount_diff.toFixed(4) }}</td>
              <td class="px-3 py-1 font-mono text-slate-500">{{ m.proposed_by }}</td>
            </tr>
            <tr v-if="matches.length === 0">
              <td colspan="8" class="px-3 py-6 text-center text-slate-500">
                {{ matchesLoading ? 'Loading…' : 'No matches in this state.' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
