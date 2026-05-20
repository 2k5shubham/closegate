<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  listEscalations,
  resolveEscalation,
  type ApiError,
  type EscalationRecord,
} from '../../api';
import { useSessionStore } from '../../stores/session';
import { fmtTs, daysSince } from '../../lib/format';

const session = useSessionStore();

const escalations = ref<EscalationRecord[]>([]);
const loadError = ref<string | null>(null);
const expanded = ref<Set<string>>(new Set());
const inFlight = ref<Set<string>>(new Set());
const lastResolveError = ref<string | null>(null);

async function refresh() {
  try {
    loadError.value = null;
    const out = await listEscalations();
    escalations.value = out.items ?? [];
  } catch (e) {
    loadError.value = (e as ApiError).error ?? 'failed to load escalations';
  }
}
onMounted(refresh);

function toggle(id: string) {
  if (expanded.value.has(id)) expanded.value.delete(id);
  else expanded.value.add(id);
  expanded.value = new Set(expanded.value);
}

const visible = computed<EscalationRecord[]>(() =>
  escalations.value.filter(e => e.status === 'PENDING'),
);

async function act(
  id: string,
  resolution: 'RESOLVED_CONFIRM' | 'RESOLVED_REJECT' | 'WITHDRAWN',
) {
  if (!session.sessionId) {
    lastResolveError.value = 'No session — refresh to create one.';
    return;
  }
  inFlight.value.add(id);
  inFlight.value = new Set(inFlight.value);
  lastResolveError.value = null;
  try {
    const out = (await resolveEscalation(
      id, session.sessionId, resolution,
    )) as Record<string, unknown>;
    if (out.error) {
      lastResolveError.value = String(out.error);
      return;
    }
    await refresh();
  } catch (e: unknown) {
    lastResolveError.value = (e as ApiError).error ?? 'resolve failed';
  } finally {
    inFlight.value.delete(id);
    inFlight.value = new Set(inFlight.value);
  }
}
</script>

<template>
  <section class="bg-white rounded-lg border border-slate-200">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
      <div class="flex items-baseline gap-2">
        <h2 class="font-medium text-slate-900">Escalations</h2>
        <span v-if="!loadError" class="text-xs text-slate-500">
          {{ visible.length }} pending
        </span>
      </div>
      <button class="text-xs text-slate-500 hover:text-slate-900" @click="refresh">
        Refresh
      </button>
    </header>

    <div v-if="loadError" class="px-4 py-3 text-xs text-rose-700 bg-rose-50">
      {{ loadError }}
    </div>
    <div
      v-if="lastResolveError"
      class="px-4 py-2 text-xs text-rose-900 bg-rose-50 border-b border-rose-200"
    >
      {{ lastResolveError }}
    </div>

    <div v-if="visible.length === 0 && !loadError" class="px-4 py-6 text-center text-sm text-slate-500">
      No pending escalations. Operators can escalate a proposed match via
      the <em>Escalate</em> button on each card.
    </div>

    <ul v-else class="divide-y divide-slate-100">
      <li v-for="e in visible" :key="e.id" class="px-4 py-3">
        <div class="flex items-baseline justify-between gap-3">
          <div class="min-w-0">
            <div class="font-mono text-xs text-slate-500 truncate">{{ e.id }}</div>
            <div class="text-sm text-slate-900 mt-0.5 truncate">
              <code class="font-mono text-slate-700">{{ e.escalated_by }}</code>
              → <code class="font-mono text-slate-700">{{ e.escalated_to ?? '(any approver)' }}</code>
            </div>
            <div class="text-xs text-slate-500 mt-0.5">
              {{ fmtTs(e.created_at_utc) }} · {{ daysSince(e.created_at_utc) }}d ago · match
              <code class="font-mono">{{ e.match_id }}</code>
            </div>
          </div>
          <button
            class="text-xs text-slate-500 hover:text-slate-900 shrink-0 underline"
            @click="toggle(e.id)"
          >
            {{ expanded.has(e.id) ? 'Hide' : 'Details' }}
          </button>
        </div>

        <div v-if="expanded.has(e.id)" class="mt-2 space-y-2">
          <div class="text-xs text-slate-700 bg-slate-50 rounded px-2 py-1.5 italic">
            "{{ e.reason }}"
          </div>
          <div class="flex flex-wrap gap-2">
            <button
              class="text-xs px-2 py-1 rounded-md bg-emerald-700 hover:bg-emerald-600 text-white disabled:opacity-50"
              :disabled="inFlight.has(e.id)"
              @click="act(e.id, 'RESOLVED_CONFIRM')"
            >
              Resolve · confirm
            </button>
            <button
              class="text-xs px-2 py-1 rounded-md bg-rose-700 hover:bg-rose-600 text-white disabled:opacity-50"
              :disabled="inFlight.has(e.id)"
              @click="act(e.id, 'RESOLVED_REJECT')"
            >
              Resolve · reject
            </button>
            <button
              class="text-xs px-2 py-1 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              :disabled="inFlight.has(e.id)"
              @click="act(e.id, 'WITHDRAWN')"
            >
              Withdraw
            </button>
          </div>
          <p class="text-[11px] text-slate-500">
            SoD enforced per request: only the named approver can confirm /
            reject; only the originator can withdraw. The resolution writes
            an <code>ESCALATION_RESOLVED</code> audit row.
          </p>
        </div>
      </li>
    </ul>
  </section>
</template>
