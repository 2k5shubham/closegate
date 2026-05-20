<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import * as api from '../../api';
import type { AuditEvent } from '../../types';
import { fmtTs } from '../../lib/format';

const all = ref<AuditEvent[]>([]);
const loading = ref(false);
const error = ref<string | null>(null);

const filterActor = ref('');
const filterEvent = ref('');
const filterMatch = ref('');
const expanded = ref<Set<number>>(new Set());

// M2.3 glass-box: when an event row is expanded and carries a match_id,
// fetch and cache the full audit chain for that match so the operator
// can replay the lifecycle in one place.
const linkedChain = ref<Map<string, AuditEvent[]>>(new Map());
const linkedChainLoading = ref<Set<string>>(new Set());
const copiedRowId = ref<number | null>(null);

async function loadLinkedChain(matchId: string) {
  if (linkedChain.value.has(matchId)) return;
  linkedChainLoading.value.add(matchId);
  linkedChainLoading.value = new Set(linkedChainLoading.value);
  try {
    const r = await api.getAuditForMatch(matchId);
    linkedChain.value.set(matchId, r.items);
    linkedChain.value = new Map(linkedChain.value);
  } finally {
    linkedChainLoading.value.delete(matchId);
    linkedChainLoading.value = new Set(linkedChainLoading.value);
  }
}

function copyPayload(e: AuditEvent) {
  const json = JSON.stringify(
    {
      id: e.id,
      ts: e.ts,
      actor_id: e.actor_id,
      event_type: e.event_type,
      match_id: e.match_id,
      entry_id: e.entry_id,
      rationale: e.rationale,
      payload: e.payload,
    },
    null,
    2,
  );
  void navigator.clipboard.writeText(json).then(() => {
    copiedRowId.value = e.id;
    setTimeout(() => {
      if (copiedRowId.value === e.id) copiedRowId.value = null;
    }, 1500);
  });
}

// Date-range filter (presets + custom). Server-side via /audit?since=&until=&limit=.
type DatePreset = 'recent' | '24h' | '7d' | '30d' | 'custom';
const datePreset = ref<DatePreset>('recent');
const customSince = ref('');   // YYYY-MM-DD
const customUntil = ref('');   // YYYY-MM-DD
const limit = ref(200);

function isoDayStart(d: Date): string {
  // floor to UTC midnight, return ISO without ms.
  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())).toISOString();
}

function presetWindow(): { since?: string; until?: string } {
  const now = new Date();
  if (datePreset.value === 'recent') return {};
  if (datePreset.value === '24h')
    return { since: new Date(now.getTime() - 24 * 3600 * 1000).toISOString() };
  if (datePreset.value === '7d')
    return { since: new Date(now.getTime() - 7 * 86_400 * 1000).toISOString() };
  if (datePreset.value === '30d')
    return { since: new Date(now.getTime() - 30 * 86_400 * 1000).toISOString() };
  // custom
  const out: { since?: string; until?: string } = {};
  if (customSince.value) out.since = isoDayStart(new Date(customSince.value));
  if (customUntil.value) {
    // until is exclusive; advance one day so a single-day "until" includes it
    const d = new Date(customUntil.value);
    d.setUTCDate(d.getUTCDate() + 1);
    out.until = isoDayStart(d);
  }
  return out;
}

async function refresh() {
  loading.value = true;
  error.value = null;
  try {
    const win = presetWindow();
    const r = await api.getAudit({
      ...win,
      limit: limit.value,
    });
    all.value = r.items;
  } catch (e: unknown) {
    error.value = (e as { error?: string }).error ?? 'audit fetch failed';
  } finally {
    loading.value = false;
  }
}

const filtered = computed(() =>
  all.value.filter((e) => {
    if (filterActor.value && !e.actor_id.toLowerCase().includes(filterActor.value.toLowerCase()))
      return false;
    if (filterEvent.value && !e.event_type.toLowerCase().includes(filterEvent.value.toLowerCase()))
      return false;
    if (filterMatch.value && (e.match_id ?? '').toLowerCase().indexOf(filterMatch.value.toLowerCase()) === -1)
      return false;
    return true;
  }),
);

const eventClass: Record<string, string> = {
  MATCH_PROPOSED: 'bg-slate-100 text-slate-800',
  MATCH_CONFIRMED: 'bg-emerald-100 text-emerald-800',
  MATCH_REJECTED: 'bg-rose-100 text-rose-800',
  POLICY_VIOLATION: 'bg-rose-200 text-rose-900',
  APPROVAL_REQUIRED: 'bg-amber-100 text-amber-900',
  ENTRY_FLAGGED: 'bg-violet-100 text-violet-800',
  AUDIT_VERIFY_PROBE: 'bg-slate-100 text-slate-500',
  VALIDATE_PROBE: 'bg-slate-100 text-slate-500',
};

function eventBadgeClass(evt: string): string {
  return eventClass[evt] ?? 'bg-slate-100 text-slate-700';
}

function toggle(id: number) {
  if (expanded.value.has(id)) expanded.value.delete(id);
  else expanded.value.add(id);
  expanded.value = new Set(expanded.value);
  // When opening a row that links a match, lazily fetch the full chain.
  const opened = expanded.value.has(id);
  if (opened) {
    const e = all.value.find(x => x.id === id);
    if (e?.match_id) void loadLinkedChain(e.match_id);
  }
}

onMounted(refresh);
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
      <h2 class="font-medium text-slate-900">Audit trail</h2>
      <button
        class="text-xs text-slate-500 hover:text-slate-900"
        @click="refresh"
        :disabled="loading"
      >
        {{ loading ? 'Refreshing…' : 'Refresh' }}
      </button>
    </header>

    <!-- Date-range filter row. Presets refresh server-side; custom needs both -->
    <!-- since and until set, then click Refresh. -->
    <div class="px-4 py-2 border-b border-slate-100 flex items-center gap-2 flex-wrap text-xs">
      <span class="text-slate-500">Range:</span>
      <div class="flex gap-1">
        <button
          v-for="p in (['recent','24h','7d','30d','custom'] as const)"
          :key="p"
          class="px-2 py-0.5 rounded-full border transition"
          :class="datePreset === p
            ? 'bg-slate-900 text-white border-slate-900'
            : 'border-slate-300 text-slate-600 hover:bg-slate-100'"
          @click="datePreset = p; if (p !== 'custom') refresh();"
        >
          {{ p === 'recent' ? 'Recent' : p === '24h' ? 'Last 24h' : p === '7d' ? 'Last 7d' : p === '30d' ? 'Last 30d' : 'Custom' }}
        </button>
      </div>
      <template v-if="datePreset === 'custom'">
        <input
          v-model="customSince"
          type="date"
          class="px-2 py-0.5 border border-slate-300 rounded"
          aria-label="Since"
        />
        <span class="text-slate-400">→</span>
        <input
          v-model="customUntil"
          type="date"
          class="px-2 py-0.5 border border-slate-300 rounded"
          aria-label="Until"
        />
        <button
          class="px-2 py-0.5 rounded bg-slate-900 text-white"
          @click="refresh"
          :disabled="loading"
        >Apply</button>
      </template>
      <span class="ml-auto text-slate-500">
        showing {{ filtered.length }} of {{ all.length }}
        <span class="text-slate-400">(server limit {{ limit }})</span>
      </span>
    </div>

    <div class="px-4 py-2 border-b border-slate-100 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
      <input
        v-model="filterActor"
        placeholder="filter actor (e.g. engine, llm:, human:)"
        class="px-2 py-1 border border-slate-300 rounded"
      />
      <input
        v-model="filterEvent"
        placeholder="filter event_type"
        class="px-2 py-1 border border-slate-300 rounded"
      />
      <input
        v-model="filterMatch"
        placeholder="filter match_id"
        class="px-2 py-1 border border-slate-300 rounded"
      />
    </div>

    <div v-if="error" class="px-4 py-2 text-xs text-rose-700 bg-rose-50">{{ error }}</div>

    <div class="overflow-x-auto">
      <table class="min-w-full text-xs">
        <thead class="bg-slate-50 text-slate-500 uppercase tracking-wide">
          <tr>
            <th class="px-3 py-2 text-left font-medium">id</th>
            <th class="px-3 py-2 text-left font-medium">ts</th>
            <th class="px-3 py-2 text-left font-medium">actor</th>
            <th class="px-3 py-2 text-left font-medium">event</th>
            <th class="px-3 py-2 text-left font-medium">match</th>
            <th class="px-3 py-2 text-left font-medium">rationale</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <template v-for="e in filtered" :key="e.id">
            <tr
              class="hover:bg-slate-50 cursor-pointer"
              @click="toggle(e.id)"
            >
              <td class="px-3 py-1.5 font-mono text-slate-500">{{ e.id }}</td>
              <td class="px-3 py-1.5 tabular-nums">{{ fmtTs(e.ts) }}</td>
              <td class="px-3 py-1.5 font-mono">{{ e.actor_id }}</td>
              <td class="px-3 py-1.5">
                <span
                  class="px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide"
                  :class="eventBadgeClass(e.event_type)"
                >
                  {{ e.event_type }}
                </span>
              </td>
              <td class="px-3 py-1.5 font-mono text-slate-500">{{ e.match_id ?? '—' }}</td>
              <td class="px-3 py-1.5 truncate max-w-xs">{{ e.rationale ?? '' }}</td>
            </tr>
            <tr v-if="expanded.has(e.id)" class="bg-slate-50">
              <td colspan="6" class="px-3 py-2 space-y-3">
                <!-- Verbatim policy violation, when present -->
                <div v-if="e.payload?.rule_text" class="rounded bg-rose-50 border border-rose-200 px-3 py-2">
                  <div class="text-rose-900 text-xs font-medium">{{ e.payload.reason }}</div>
                  <div class="text-rose-800 text-xs mt-1">{{ e.payload.rule_text }}</div>
                  <div class="text-rose-600 text-[10px] font-mono mt-1">
                    {{ e.payload.rule_source }}
                  </div>
                </div>

                <!-- Glass-box: full audit chain for the linked match -->
                <div
                  v-if="e.match_id"
                  class="rounded border border-slate-200 bg-white px-3 py-2"
                >
                  <div class="flex items-baseline justify-between mb-1.5">
                    <div class="text-[11px] uppercase tracking-wide text-slate-500 font-semibold">
                      Match audit chain
                      <span class="font-mono normal-case text-slate-700 ml-1">{{ e.match_id }}</span>
                    </div>
                    <span
                      v-if="linkedChainLoading.has(e.match_id)"
                      class="text-[10px] text-slate-400"
                    >loading…</span>
                  </div>
                  <ol
                    v-if="linkedChain.get(e.match_id)?.length"
                    class="border-l-2 border-slate-200 pl-3 space-y-1.5"
                  >
                    <li
                      v-for="le in linkedChain.get(e.match_id) ?? []"
                      :key="le.id"
                      class="text-[11px]"
                      :class="le.id === e.id ? 'font-semibold text-slate-900' : 'text-slate-600'"
                    >
                      <span class="tabular-nums">{{ fmtTs(le.ts) }}</span>
                      <span
                        class="ml-2 px-1 py-0.5 rounded text-[10px]"
                        :class="eventBadgeClass(le.event_type)"
                      >{{ le.event_type }}</span>
                      <span class="ml-2 font-mono">{{ le.actor_id }}</span>
                      <span v-if="le.id === e.id" class="ml-1 text-slate-500">← this event</span>
                    </li>
                  </ol>
                  <div
                    v-else-if="!linkedChainLoading.has(e.match_id)"
                    class="text-[11px] text-slate-400 italic"
                  >No linked events.</div>
                </div>

                <!-- Raw payload + copy button for auditor workpapers -->
                <div class="flex items-center justify-between">
                  <div class="text-[11px] uppercase tracking-wide text-slate-500 font-semibold">
                    Raw payload
                  </div>
                  <button
                    class="text-[11px] underline text-slate-600 hover:text-slate-900"
                    @click="copyPayload(e)"
                  >
                    {{ copiedRowId === e.id ? 'Copied ✓' : 'Copy JSON' }}
                  </button>
                </div>
                <pre class="text-[11px] text-slate-700 whitespace-pre-wrap font-mono">{{ JSON.stringify(e.payload, null, 2) }}</pre>
              </td>
            </tr>
          </template>
          <tr v-if="filtered.length === 0">
            <td colspan="6" class="px-3 py-6 text-center text-slate-500">
              {{ loading ? 'Loading…' : 'No matching events.' }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
