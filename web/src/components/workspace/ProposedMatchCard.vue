<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import type { Match } from '../../types';
import { useReconStore } from '../../stores/recon';
import { fmtUsd } from '../../lib/format';
import EntryDiff from './EntryDiff.vue';
import EscalateButton from './EscalateButton.vue';

const props = defineProps<{
  match: Match;
  selectable?: boolean;
  selected?: boolean;
}>();
const emit = defineEmits<{
  (e: 'review', match: Match, action: 'confirm' | 'reject'): void;
  (e: 'select', matchId: string, on: boolean): void;
}>();

const recon = useReconStore();
const expanded = ref(false);

const detail = computed(() => recon.proposedDetail.get(props.match.id) ?? null);

const aboveThreshold = computed(
  () => props.match.amount_usd > recon.materialityThreshold,
);

const typeLabel: Record<string, string> = {
  exact_match: 'EXACT',
  fuzzy_match: 'FUZZY',
  multi_to_one: 'MULTI',
};

const typeClass: Record<string, string> = {
  exact_match: 'bg-emerald-100 text-emerald-800',
  fuzzy_match: 'bg-amber-100 text-amber-800',
  multi_to_one: 'bg-violet-100 text-violet-800',
};

const sourceClass: Record<string, string> = {
  engine: 'bg-slate-200 text-slate-800',
  llm: 'bg-blue-100 text-blue-800',
  human: 'bg-emerald-100 text-emerald-800',
};

async function toggleExpand() {
  expanded.value = !expanded.value;
  if (expanded.value) {
    await recon.loadProposedDetail(props.match.id);
  }
}

onMounted(() => {
  // Pre-fetch the first card's detail so the layout doesn't jump on click.
});
</script>

<template>
  <article
    class="rounded-lg border border-slate-200 bg-white"
    :class="aboveThreshold && 'border-amber-300'"
  >
    <header
      class="px-4 py-3 flex items-start justify-between gap-3 cursor-pointer"
      @click="toggleExpand"
    >
      <div class="flex items-center gap-2 flex-wrap">
        <input
          v-if="selectable"
          type="checkbox"
          :checked="selected"
          class="mr-1 cursor-pointer"
          @click.stop
          @change="(ev) => emit('select', match.id, (ev.target as HTMLInputElement).checked)"
        />
        <span
          class="px-2 py-0.5 rounded text-[10px] font-bold tracking-wide"
          :class="typeClass[match.match_type]"
        >
          {{ typeLabel[match.match_type] }}
        </span>
        <span
          class="px-2 py-0.5 rounded text-[10px] font-bold tracking-wide"
          :class="sourceClass[match.source]"
        >
          {{ match.source.toUpperCase() }}
        </span>
        <span class="font-mono text-xs text-slate-500">{{ match.gl_entry_id }}</span>
        <span v-if="match.sl_entry_ids.length > 1" class="text-xs text-slate-500">
          + {{ match.sl_entry_ids.length - 1 }} more
        </span>
      </div>
      <div class="text-right">
        <div
          class="text-lg font-semibold tabular-nums"
          :class="aboveThreshold ? 'text-amber-700' : 'text-slate-900'"
        >
          {{ fmtUsd(match.amount_usd) }}
        </div>
        <div v-if="aboveThreshold" class="text-[10px] text-amber-700 uppercase tracking-wide">
          Above materiality
        </div>
      </div>
    </header>

    <section v-if="expanded" class="px-4 pb-4">
      <div v-if="!detail" class="text-sm text-slate-500 py-4 text-center">Loading…</div>
      <template v-else>
        <EntryDiff :gl="detail.gl" :sl="detail.sl" />

        <div class="mt-4 flex items-center justify-end gap-2">
          <EscalateButton :match-id="match.id" />
          <button
            class="px-3 py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50"
            @click="emit('review', match, 'reject')"
          >
            Reject
          </button>
          <button
            class="px-3 py-1.5 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800"
            @click="emit('review', match, 'confirm')"
          >
            Approve
          </button>
        </div>
      </template>
    </section>

    <footer
      v-if="!expanded"
      class="px-4 pb-3 text-xs text-slate-500 flex items-center justify-between"
    >
      <span>
        proposed by
        <code class="text-slate-700">{{ match.proposed_by }}</code>
      </span>
      <span>tap to review</span>
    </footer>
  </article>
</template>
