<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { getEntities, type ApiError } from '../../api';
import type {
  ApInvoiceQueueItem,
  EntityRegistryEntry,
  EntityRegistryResponse,
} from '../../types';
import { fmtDecimalAmount } from '../../lib/format';

const props = defineProps<{ invoices: ApInvoiceQueueItem[] }>();

const registry = ref<EntityRegistryResponse | null>(null);
const loadError = ref<string | null>(null);

async function refresh() {
  try {
    registry.value = await getEntities();
    loadError.value = null;
  } catch (e) {
    loadError.value = (e as ApiError).error ?? 'failed to load entities';
  }
}
onMounted(refresh);

interface EntityRollup {
  entity: EntityRegistryEntry | null;   // null = unmapped entity_id
  entity_id: string;
  invoice_count: number;
  matched_ok: number;
  anomalies: number;
  total_by_currency: Record<string, number>;
}

const rollups = computed<EntityRollup[]>(() => {
  // Group invoices by entity_id; null/missing → "(no entity)".
  const groups = new Map<string, ApInvoiceQueueItem[]>();
  for (const inv of props.invoices) {
    const key = inv.entity_id ?? '(no entity)';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(inv);
  }

  const byId = new Map<string, EntityRegistryEntry>();
  for (const e of registry.value?.items ?? []) byId.set(e.entity_id, e);

  const out: EntityRollup[] = [];
  for (const [eid, invs] of groups.entries()) {
    const totals: Record<string, number> = {};
    let ok = 0;
    let anom = 0;
    for (const inv of invs) {
      const n = Number(inv.total);
      if (isFinite(n)) totals[inv.currency] = (totals[inv.currency] ?? 0) + n;
      const outcome = inv.latest_match?.outcome;
      if (outcome === 'OK') ok++;
      else if (outcome) anom++;
    }
    out.push({
      entity: byId.get(eid) ?? null,
      entity_id: eid,
      invoice_count: invs.length,
      matched_ok: ok,
      anomalies: anom,
      total_by_currency: totals,
    });
  }
  // Stable order: registered entities by name, then unmapped.
  out.sort((a, b) => {
    const an = a.entity?.name ?? '~' + a.entity_id;
    const bn = b.entity?.name ?? '~' + b.entity_id;
    return an.localeCompare(bn);
  });
  return out;
});

const show = computed(() => rollups.value.length > 1);
</script>

<template>
  <div
    v-if="show && !loadError"
    class="rounded-lg border border-slate-200 bg-white"
  >
    <header class="px-4 py-2 border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-600 font-medium">
      Per-entity breakdown
      <span class="normal-case text-slate-500 font-normal ml-1">
        ({{ rollups.length }} entit{{ rollups.length === 1 ? 'y' : 'ies' }})
      </span>
    </header>
    <ul class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 p-3">
      <li
        v-for="r in rollups"
        :key="r.entity_id"
        class="rounded-md border border-slate-200 bg-slate-50/50 p-3"
      >
        <div class="flex items-baseline justify-between gap-2">
          <div>
            <div class="text-sm font-medium text-slate-900">
              {{ r.entity?.name ?? r.entity_id }}
            </div>
            <div class="text-[10px] uppercase tracking-wide text-slate-500">
              <code>{{ r.entity_id }}</code>
              <span v-if="r.entity?.timezone"> · {{ r.entity.timezone }}</span>
            </div>
          </div>
          <div class="text-right">
            <div class="text-lg font-semibold tabular-nums text-slate-900">
              {{ r.invoice_count }}
            </div>
            <div class="text-[10px] uppercase tracking-wide text-slate-500">
              invoices
            </div>
          </div>
        </div>
        <div class="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs">
          <span class="text-emerald-700 tabular-nums">
            {{ r.matched_ok }} OK
          </span>
          <span
            v-if="r.anomalies > 0"
            class="text-amber-700 tabular-nums"
          >
            {{ r.anomalies }} anomal{{ r.anomalies === 1 ? 'y' : 'ies' }}
          </span>
          <span
            v-for="(sum, cur) in r.total_by_currency"
            :key="cur"
            class="text-slate-600 tabular-nums"
          >
            {{ fmtDecimalAmount(String(sum), cur) }}
          </span>
        </div>
      </li>
    </ul>
  </div>
</template>
