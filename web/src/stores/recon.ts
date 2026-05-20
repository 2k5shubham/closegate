// Reconciliation state store: KPIs, proposed matches, exceptions, policy,
// and a single source of truth for *all* entries (paginated once for the
// timeline + list filters).

import { defineStore } from 'pinia';
import { computed, ref } from 'vue';
import * as api from '../api';
import type { Entry, Match, MatchDetail, PolicySpec, ReconStatus } from '../types';
import { useSessionStore } from './session';

const POLL_MS = 5000;

export interface BatchResultEntry {
  match_id: string;
  ok: boolean;
  state?: string;
  requires_human_approval?: boolean;
  error?: string;
  policy_violation?: {
    reason: string;
    rule_text: string;
    rule_source: string;
  };
}

export const useReconStore = defineStore('recon', () => {
  const status = ref<ReconStatus | null>(null);
  const proposed = ref<Match[]>([]);
  const proposedDetail = ref<Map<string, MatchDetail>>(new Map());
  const exceptions = ref<Entry[]>([]);
  const entries = ref<Entry[]>([]); // all GL+SL entries, paginated
  const policy = ref<PolicySpec | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  // Filtering state (consumed by WorkspaceView lists + OperationsTimeline).
  // dateRangeFilter is inclusive on both ends, ISO date strings (YYYY-MM-DD).
  // selectedPeriod is YYYY-MM; defaults to the latest period in the data.
  const dateRangeFilter = ref<[string, string] | null>(null);
  const selectedPeriod = ref<string | null>(null);

  let pollTimer: number | null = null;
  // Entries don't have their own timer: they only change via state transitions
  // (recon run / confirm / reject), which all call refreshAll() — that's the
  // one place loadEntries() needs to fire. Polling /entries was paginating 4
  // MCP sessions every 15s for data that's static between mutations.

  const materialityThreshold = computed(() => policy.value?.materiality_threshold_usd ?? 10000);
  const totalProposed = computed(() => proposed.value.length);
  const aboveThresholdCount = computed(
    () => proposed.value.filter((m) => m.amount_usd > materialityThreshold.value).length,
  );

  // Indexed view for joining matches → entries by gl_entry_id.
  const entriesById = computed(() => {
    const m = new Map<string, Entry>();
    for (const e of entries.value) m.set(e.entry_id, e);
    return m;
  });

  // Available close periods (YYYY-MM) derived from the data, oldest → newest.
  const availablePeriods = computed<string[]>(() => {
    const set = new Set<string>();
    for (const e of entries.value) set.add(e.ts.slice(0, 7));
    return [...set].sort();
  });

  async function refreshStatus() {
    try {
      status.value = await api.getStatus();
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'status failed';
    }
  }

  async function loadProposed() {
    loading.value = true;
    try {
      const r = await api.getMatchesByState('PROPOSED_MATCH');
      proposed.value = r.items;
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'matches failed';
    } finally {
      loading.value = false;
    }
  }

  async function loadProposedDetail(id: string): Promise<MatchDetail | null> {
    if (proposedDetail.value.has(id)) return proposedDetail.value.get(id)!;
    try {
      const detail = await api.getMatch(id);
      proposedDetail.value.set(id, detail);
      proposedDetail.value = new Map(proposedDetail.value);
      return detail;
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'match detail failed';
      return null;
    }
  }

  async function loadExceptions() {
    try {
      const r = await api.getExceptions();
      exceptions.value = r.items;
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'exceptions failed';
    }
  }

  async function loadEntries() {
    try {
      entries.value = await api.getAllEntries();
      // Default selected period to the latest one in the data, but only on
      // the first load — don't clobber user selection on subsequent refreshes.
      if (selectedPeriod.value === null && availablePeriods.value.length) {
        selectedPeriod.value = availablePeriods.value[availablePeriods.value.length - 1];
      }
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'entries failed';
    }
  }

  async function loadPolicy() {
    try {
      policy.value = await api.getPolicy();
    } catch (e: unknown) {
      error.value = (e as { error?: string }).error ?? 'policy failed';
    }
  }

  async function refreshAll() {
    await Promise.all([refreshStatus(), loadProposed(), loadExceptions(), loadEntries()]);
  }

  function startPolling() {
    if (pollTimer === null) {
      pollTimer = window.setInterval(() => void refreshStatus(), POLL_MS);
    }
  }

  function stopPolling() {
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function setDateRange(range: [string, string] | null) {
    dateRangeFilter.value = range;
  }

  function setPeriod(period: string | null) {
    selectedPeriod.value = period;
    // Period change clears any brush selection.
    dateRangeFilter.value = null;
  }

  // Returns true if a given ISO timestamp passes the active period + brush filters.
  function dateMatchesFilter(iso: string | null | undefined): boolean {
    if (!iso) return false;
    const day = iso.slice(0, 10);
    if (selectedPeriod.value && !day.startsWith(selectedPeriod.value)) return false;
    if (dateRangeFilter.value) {
      const [s, t] = dateRangeFilter.value;
      if (day < s || day > t) return false;
    }
    return true;
  }

  async function confirm(matchId: string, rationale: string) {
    const session = useSessionStore();
    if (!session.sessionId) throw new Error('no session');
    await api.confirmMatch(matchId, session.sessionId, rationale);
    proposedDetail.value.delete(matchId);
    await refreshAll();
  }

  async function reject(matchId: string, rationale: string) {
    const session = useSessionStore();
    if (!session.sessionId) throw new Error('no session');
    await api.rejectMatch(matchId, session.sessionId, rationale);
    proposedDetail.value.delete(matchId);
    await refreshAll();
  }

  // -- M2.1 batch approval ---------------------------------------------------
  // The selection lives in the store so it survives filter / search changes
  // and stays consistent with `proposed` (we prune ids that fall out).
  const selectedIds = ref<Set<string>>(new Set());

  function selectMatch(id: string, on: boolean) {
    if (on) selectedIds.value.add(id);
    else selectedIds.value.delete(id);
    selectedIds.value = new Set(selectedIds.value);
  }

  function selectAll(ids: string[]) {
    const next = new Set(selectedIds.value);
    for (const id of ids) next.add(id);
    selectedIds.value = next;
  }

  function clearSelection() {
    if (selectedIds.value.size === 0) return;
    selectedIds.value = new Set();
  }

  const selectedMatches = computed<Match[]>(() =>
    proposed.value.filter((m) => selectedIds.value.has(m.id)),
  );

  const selectedAboveThresholdCount = computed(
    () => selectedMatches.value.filter((m) => m.amount_usd > materialityThreshold.value).length,
  );

  async function runBatch(
    action: 'confirm' | 'reject',
    rationale: string,
  ): Promise<BatchResultEntry[]> {
    const session = useSessionStore();
    if (!session.sessionId) throw new Error('no session');
    const sid = session.sessionId;
    const ids = Array.from(selectedIds.value);

    // Concurrency cap to avoid hammering the engine + keep audit ordering
    // tight. 4 in flight is a comfortable default for SQLite single-writer.
    const CONCURRENCY = 4;
    const results: BatchResultEntry[] = [];

    async function worker(slice: string[]): Promise<void> {
      for (const id of slice) {
        try {
          const raw =
            action === 'confirm'
              ? await api.confirmMatch(id, sid, rationale)
              : await api.rejectMatch(id, sid, rationale);
          // The /matches/{id}/confirm endpoint mirrors the MCP confirm_match
          // shape: either {state, match} on allow, or {requires_human_approval,
          // policy_violation, match} on HITL escalation, or {policy_violation}
          // on a hard refusal.
          const r = raw as Record<string, unknown>;
          if (r.requires_human_approval) {
            results.push({
              match_id: id,
              ok: false,
              requires_human_approval: true,
              policy_violation: r.policy_violation as BatchResultEntry['policy_violation'],
            });
          } else if (r.policy_violation && !r.state) {
            results.push({
              match_id: id,
              ok: false,
              policy_violation: r.policy_violation as BatchResultEntry['policy_violation'],
            });
          } else {
            results.push({
              match_id: id,
              ok: true,
              state: typeof r.state === 'string' ? r.state : undefined,
            });
          }
        } catch (e: unknown) {
          const err = e as { error?: string };
          results.push({
            match_id: id,
            ok: false,
            error: err.error ?? 'request failed',
          });
        }
        // Prune detail cache so the next refresh re-fetches if needed.
        proposedDetail.value.delete(id);
      }
    }

    // Split ids round-robin into N workers.
    const chunks: string[][] = Array.from({ length: CONCURRENCY }, () => []);
    ids.forEach((id, i) => chunks[i % CONCURRENCY].push(id));
    await Promise.all(chunks.map(worker));

    // Refresh once at the end so the UI shows the post-batch state.
    await refreshAll();
    // Clear successful selections; keep failed ones so the operator can
    // re-review them in context.
    const stillSelected = new Set<string>(
      results.filter((r) => !r.ok).map((r) => r.match_id),
    );
    selectedIds.value = stillSelected;

    return results;
  }

  return {
    status,
    proposed,
    proposedDetail,
    exceptions,
    entries,
    entriesById,
    policy,
    loading,
    error,
    materialityThreshold,
    totalProposed,
    aboveThresholdCount,
    dateRangeFilter,
    selectedPeriod,
    availablePeriods,
    refreshStatus,
    loadProposed,
    loadProposedDetail,
    loadExceptions,
    loadEntries,
    loadPolicy,
    refreshAll,
    startPolling,
    stopPolling,
    setDateRange,
    setPeriod,
    dateMatchesFilter,
    confirm,
    reject,
    // M2.1 batch
    selectedIds,
    selectedMatches,
    selectedAboveThresholdCount,
    selectMatch,
    selectAll,
    clearSelection,
    runBatch,
  };
});
