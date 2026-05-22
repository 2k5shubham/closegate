<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import OperationsTimeline from '../components/workspace/OperationsTimeline.vue';
import ExceptionQueue from '../components/workspace/ExceptionQueue.vue';
import ProposedMatchCard from '../components/workspace/ProposedMatchCard.vue';
import OperatorChatOverlay from '../components/workspace/OperatorChatOverlay.vue';
import ApprovalModal from '../components/workspace/ApprovalModal.vue';
import MultiTzOverlapBanner from '../components/workspace/MultiTzOverlapBanner.vue';
import BatchActionBar from '../components/workspace/BatchActionBar.vue';
import BatchResultModal from '../components/workspace/BatchResultModal.vue';
import AnomalyPanel from '../components/workspace/AnomalyPanel.vue';
import EscalationInbox from '../components/workspace/EscalationInbox.vue';
import type { Match, MatchType, PolicyViolation } from '../types';
import { useReconStore, type BatchResultEntry } from '../stores/recon';
import { useSessionStore } from '../stores/session';
import { loadFilters, saveFilters } from '../lib/filters';

const recon = useReconStore();
const session = useSessionStore();

const modalOpen = ref(false);
const modalMatch = ref<Match | null>(null);
const modalAction = ref<'confirm' | 'reject'>('confirm');
const modalEnvelopeReason = ref<PolicyViolation | undefined>(undefined);

function openReview(
  match: Match,
  action: 'confirm' | 'reject',
  envelopeReason?: PolicyViolation,
) {
  modalMatch.value = match;
  modalAction.value = action;
  modalEnvelopeReason.value = envelopeReason;
  modalOpen.value = true;
}

// --- Filtering on the proposed-match list -----------------------------------

type QuickFilter = 'all' | 'above' | 'exact' | 'fuzzy' | 'multi';
const quickFilter = ref<QuickFilter>('all');
const searchQuery = ref('');

const quickFilterOptions: { id: QuickFilter; label: string; type?: MatchType }[] = [
  { id: 'all', label: 'All' },
  { id: 'above', label: 'Above materiality' },
  { id: 'exact', label: 'Exact', type: 'exact_match' },
  { id: 'fuzzy', label: 'Fuzzy', type: 'fuzzy_match' },
  { id: 'multi', label: 'Multi-to-one', type: 'multi_to_one' },
];

const filtered = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return recon.proposed.filter((m) => {
    // Date filter (period + brush, applied via the recon store helper).
    // We join on the GL entry to get the timestamp.
    if (recon.dateRangeFilter || recon.selectedPeriod) {
      const gl = recon.entriesById.get(m.gl_entry_id);
      // If we don't have the entry yet (still loading), keep it visible
      // rather than hiding everything.
      if (gl && !recon.dateMatchesFilter(gl.ts)) return false;
    }
    if (quickFilter.value === 'above' && m.amount_usd <= recon.materialityThreshold) {
      return false;
    }
    if (quickFilter.value !== 'all' && quickFilter.value !== 'above') {
      const target = quickFilterOptions.find((o) => o.id === quickFilter.value)?.type;
      if (target && m.match_type !== target) return false;
    }
    if (q.length > 0) {
      const haystack = [
        m.id,
        m.gl_entry_id,
        ...m.sl_entry_ids,
        m.match_type,
        m.source,
        m.proposed_by,
      ]
        .join(' ')
        .toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
});

const counts = computed(() => ({
  all: recon.proposed.length,
  above: recon.proposed.filter((m) => m.amount_usd > recon.materialityThreshold).length,
  exact: recon.proposed.filter((m) => m.match_type === 'exact_match').length,
  fuzzy: recon.proposed.filter((m) => m.match_type === 'fuzzy_match').length,
  multi: recon.proposed.filter((m) => m.match_type === 'multi_to_one').length,
}));

// --- M2.1 batch selection ---------------------------------------------------

const filteredIds = computed(() => filtered.value.map(m => m.id));
const allFilteredSelected = computed(
  () =>
    filteredIds.value.length > 0
    && filteredIds.value.every(id => recon.selectedIds.has(id)),
);
function toggleSelectAll() {
  if (allFilteredSelected.value) {
    for (const id of filteredIds.value) recon.selectMatch(id, false);
  } else {
    recon.selectAll(filteredIds.value);
  }
}

const batchResultOpen = ref(false);
const batchResults = ref<BatchResultEntry[]>([]);
const batchAction = ref<'confirm' | 'reject'>('confirm');

function onBatchDone(action: 'confirm' | 'reject', results: BatchResultEntry[]) {
  batchAction.value = action;
  batchResults.value = results;
  batchResultOpen.value = true;
}

// --- Exception queue search -------------------------------------------------

const exceptionSearch = ref('');

// --- Keyboard navigation on the awaiting-review queue (Phase B) ------------
//
// j / k — move focus down/up through the current `filtered` list
// space  — toggle selection on the focused card
// a      — select-all (matches the header's Select-all button)
// r      — open the review modal for the focused card (confirm flow)
// ?      — show shortcut help overlay
const focusedMatchId = ref<string | null>(null);
const helpOverlayOpen = ref(false);

function focusedIndex(): number {
  const id = focusedMatchId.value;
  if (!id) return -1;
  return filtered.value.findIndex(m => m.id === id);
}

function focusNeighbor(delta: 1 | -1) {
  if (filtered.value.length === 0) return;
  const cur = focusedIndex();
  let next: number;
  if (cur < 0) {
    next = delta > 0 ? 0 : filtered.value.length - 1;
  } else {
    next = (cur + delta + filtered.value.length) % filtered.value.length;
  }
  focusedMatchId.value = filtered.value[next].id;
  void nextTick(() => {
    const el = document.querySelector(
      `[data-match-id="${focusedMatchId.value}"]`,
    ) as HTMLElement | null;
    el?.scrollIntoView({ block: 'nearest' });
  });
}

function handleKeydown(ev: KeyboardEvent) {
  const tag = (ev.target as HTMLElement | null)?.tagName?.toLowerCase();
  if (tag === 'input' || tag === 'textarea' || (ev.target as HTMLElement)?.isContentEditable) {
    return;  // don't capture while typing in inputs
  }
  if (ev.metaKey || ev.ctrlKey || ev.altKey) return;

  if (ev.key === 'j') { ev.preventDefault(); focusNeighbor(1); }
  else if (ev.key === 'k') { ev.preventDefault(); focusNeighbor(-1); }
  else if (ev.key === 'a') { ev.preventDefault(); toggleSelectAll(); }
  else if (ev.key === ' ') {
    const id = focusedMatchId.value;
    if (id) {
      ev.preventDefault();
      recon.selectMatch(id, !recon.selectedIds.has(id));
    }
  }
  else if (ev.key === 'r') {
    const id = focusedMatchId.value;
    const m = id ? filtered.value.find(x => x.id === id) : null;
    if (m) {
      ev.preventDefault();
      openReview(m, 'confirm');
    }
  }
  else if (ev.key === '?') {
    ev.preventDefault();
    helpOverlayOpen.value = !helpOverlayOpen.value;
  }
  else if (ev.key === 'Escape' && helpOverlayOpen.value) {
    helpOverlayOpen.value = false;
  }
}

// --- Filter persistence (Phase B) -----------------------------------------
//
// Restore on mount AFTER recon.refreshAll() so the period dropdown's
// options are populated (otherwise selectedPeriod might be rejected as
// invalid). Save on any change via watchers.

function persistFilters() {
  saveFilters({
    quickFilter: quickFilter.value,
    searchQuery: searchQuery.value,
    exceptionSearch: exceptionSearch.value,
    selectedPeriod: recon.selectedPeriod,
    dateRangeFilter: recon.dateRangeFilter,
  });
}

watch(
  () => [
    quickFilter.value,
    searchQuery.value,
    exceptionSearch.value,
    recon.selectedPeriod,
    recon.dateRangeFilter,
  ],
  persistFilters,
  { deep: true },
);

onMounted(async () => {
  await session.ensure();
  await Promise.all([recon.refreshAll(), recon.loadPolicy()]);

  // Restore filters after data is loaded so period options validate.
  const saved = loadFilters();
  if (saved.quickFilter && typeof saved.quickFilter === 'string') {
    quickFilter.value = saved.quickFilter as QuickFilter;
  }
  if (typeof saved.searchQuery === 'string') searchQuery.value = saved.searchQuery;
  if (typeof saved.exceptionSearch === 'string') exceptionSearch.value = saved.exceptionSearch;
  if (saved.selectedPeriod !== undefined) recon.setPeriod(saved.selectedPeriod);
  if (saved.dateRangeFilter !== undefined) recon.setDateRange(saved.dateRangeFilter);

  window.addEventListener('keydown', handleKeydown);
});

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown);
});
</script>

<template>
  <!-- Use the full viewport width; two equal columns under the timeline. -->
  <div class="px-3 sm:px-4 lg:px-6 py-4 space-y-4">
    <MultiTzOverlapBanner />
    <OperationsTimeline />

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
      <!-- LEFT: Awaiting review with full filter bar -->
      <section class="bg-white rounded-lg border border-slate-200">
        <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
          <h2 class="font-medium text-slate-900">Awaiting review</h2>
          <div class="flex items-center gap-3 text-xs text-slate-500">
            <button
              v-if="filtered.length > 0"
              class="underline text-slate-600 hover:text-slate-900"
              @click="toggleSelectAll"
            >
              {{ allFilteredSelected ? 'Deselect all' : 'Select all' }}
            </button>
            <span>
              showing {{ filtered.length }} of {{ recon.proposed.length }}
              <span v-if="recon.aboveThresholdCount > 0">·
                <span class="text-amber-700">{{ recon.aboveThresholdCount }} above materiality</span>
              </span>
            </span>
          </div>
        </header>

        <div class="px-4 py-2 border-b border-slate-100 space-y-2">
          <div class="relative">
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Filter by id, GL/SL, type, actor…"
              class="w-full text-sm sm:text-xs px-3 py-2 sm:py-1.5 border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-slate-400 pr-10"
            />
            <button
              v-if="searchQuery"
              class="absolute right-1 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 text-xs w-8 h-8 grid place-items-center"
              @click="searchQuery = ''"
              aria-label="Clear search"
            >✕</button>
          </div>
          <div class="flex flex-wrap gap-1 text-xs">
            <button
              v-for="opt in quickFilterOptions"
              :key="opt.id"
              class="px-2.5 py-1.5 sm:py-0.5 rounded-full border transition tabular-nums"
              :class="quickFilter === opt.id
                ? 'bg-slate-900 text-white border-slate-900'
                : 'border-slate-300 text-slate-600 hover:bg-slate-100'"
              @click="quickFilter = opt.id"
            >
              {{ opt.label }}
              <span class="opacity-70 ml-1">{{ counts[opt.id] }}</span>
            </button>
          </div>
        </div>

        <div v-if="recon.proposed.length === 0" class="px-4 py-8 text-center text-sm text-slate-500">
          <span v-if="recon.loading">Loading…</span>
          <span v-else>No proposed matches. Run a recon pass to find new candidates.</span>
        </div>
        <div v-else-if="filtered.length === 0" class="px-4 py-8 text-center text-sm text-slate-500">
          No matches under the current filter.
          <button class="underline ml-1" @click="searchQuery = ''; quickFilter = 'all'">Clear</button>
        </div>
        <div v-else class="px-4 py-3 space-y-3">
          <div
            v-for="m in filtered"
            :key="m.id"
            :data-match-id="m.id"
            :class="focusedMatchId === m.id ? 'ring-2 ring-slate-400 rounded-lg' : ''"
          >
            <ProposedMatchCard
              :match="m"
              :selectable="true"
              :selected="recon.selectedIds.has(m.id)"
              @review="openReview"
              @select="(id, on) => recon.selectMatch(id, on)"
            />
          </div>
        </div>
      </section>

      <!-- RIGHT: Escalation inbox + Anomalies + Exceptions queue -->
      <div class="space-y-4">
        <EscalationInbox />
        <AnomalyPanel />
        <ExceptionQueue :search="exceptionSearch" @update:search="exceptionSearch = $event" />
      </div>
    </div>

    <!-- Keyboard shortcut help overlay (toggle with ?) -->
    <div
      v-if="helpOverlayOpen"
      class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50"
      @click.self="helpOverlayOpen = false"
    >
      <div class="bg-white rounded-lg shadow-xl max-w-sm w-full">
        <header class="px-5 py-3 border-b border-slate-200 flex items-baseline justify-between">
          <h2 class="text-base font-semibold">Keyboard shortcuts</h2>
          <button class="text-xs text-slate-500 hover:text-slate-900" @click="helpOverlayOpen = false">
            Close · Esc
          </button>
        </header>
        <dl class="px-5 py-3 text-sm space-y-2">
          <div class="flex justify-between"><dt><kbd class="font-mono bg-slate-100 px-1.5 rounded">j</kbd> / <kbd class="font-mono bg-slate-100 px-1.5 rounded">k</kbd></dt><dd class="text-slate-600">next / previous match</dd></div>
          <div class="flex justify-between"><dt><kbd class="font-mono bg-slate-100 px-1.5 rounded">space</kbd></dt><dd class="text-slate-600">toggle selection on focused match</dd></div>
          <div class="flex justify-between"><dt><kbd class="font-mono bg-slate-100 px-1.5 rounded">a</kbd></dt><dd class="text-slate-600">select-all (within current filter)</dd></div>
          <div class="flex justify-between"><dt><kbd class="font-mono bg-slate-100 px-1.5 rounded">r</kbd></dt><dd class="text-slate-600">review focused match (approve flow)</dd></div>
          <div class="flex justify-between"><dt><kbd class="font-mono bg-slate-100 px-1.5 rounded">?</kbd></dt><dd class="text-slate-600">toggle this help</dd></div>
        </dl>
        <footer class="px-5 py-2 border-t border-slate-200 text-xs text-slate-500">
          Shortcuts are disabled while typing in inputs.
        </footer>
      </div>
    </div>

    <!-- Operator chat slides in from the right when invoked. -->
    <OperatorChatOverlay @review="openReview" />

    <ApprovalModal
      :open="modalOpen"
      :match="modalMatch"
      :action="modalAction"
      :envelope-reason="modalEnvelopeReason"
      @close="modalOpen = false"
      @done="modalOpen = false"
    />

    <!-- M2.1 batch flow: sticky action bar + result modal. -->
    <BatchActionBar @done="onBatchDone" />
    <BatchResultModal
      :open="batchResultOpen"
      :results="batchResults"
      :action="batchAction"
      @close="batchResultOpen = false"
    />
  </div>
</template>
