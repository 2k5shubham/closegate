<script setup lang="ts">
import { computed, ref } from 'vue';
import { escalateMatch, type ApiError } from '../../api';
import { useSessionStore } from '../../stores/session';

const props = defineProps<{ matchId: string }>();
const emit = defineEmits<{ (e: 'escalated'): void }>();

const session = useSessionStore();

const open = ref(false);
const reason = ref('');
const escalatedTo = ref('');
const submitting = ref(false);
const error = ref<string | null>(null);

const canSubmit = computed(() => reason.value.trim().length > 0);

function show(ev: Event) {
  ev.stopPropagation();
  open.value = true;
  reason.value = '';
  escalatedTo.value = '';
  error.value = null;
}

function close() {
  if (submitting.value) return;
  open.value = false;
}

async function submit() {
  if (!session.sessionId) {
    error.value = 'No session';
    return;
  }
  if (!canSubmit.value) {
    error.value = 'Reason is required.';
    return;
  }
  submitting.value = true;
  error.value = null;
  try {
    const target = escalatedTo.value.trim() || null;
    const out = (await escalateMatch(
      props.matchId,
      session.sessionId,
      reason.value.trim(),
      target,
    )) as Record<string, unknown>;
    if (out.error) {
      error.value = String(out.error);
      return;
    }
    emit('escalated');
    open.value = false;
  } catch (e: unknown) {
    error.value = (e as ApiError).error ?? 'escalation request failed';
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <button
    class="px-3 py-1.5 rounded-md text-sm border border-amber-400 text-amber-800 hover:bg-amber-50"
    @click="show"
  >
    Escalate
  </button>

  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm"
    @click.self="close"
  >
    <div class="bg-white rounded-lg shadow-xl max-w-md w-full">
      <header class="px-5 py-4 border-b border-slate-200">
        <h2 class="text-lg font-semibold">Escalate to a manager</h2>
        <div class="text-xs text-slate-500 mt-0.5 font-mono">{{ matchId }}</div>
      </header>

      <section class="px-5 py-4 space-y-3">
        <div>
          <label class="text-sm text-slate-700">
            Reason <span class="text-rose-600">*</span>
          </label>
          <textarea
            v-model="reason"
            rows="3"
            class="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            placeholder="Why does this need a manager? (e.g. amount unusual for this vendor, need second opinion on classification…)"
          ></textarea>
        </div>
        <div>
          <label class="text-sm text-slate-700">
            Escalate to
            <span class="text-slate-400 text-xs">(optional — actor id like <code>human:bob</code>; leave blank for any approver)</span>
          </label>
          <input
            v-model="escalatedTo"
            type="text"
            class="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-slate-400"
            placeholder="human:bob"
          />
        </div>
        <p class="text-xs text-slate-500">
          Records a <code>MATCH_ESCALATED</code> audit row and queues an
          <code>escalation.notify</code> outbox event. The eventual
          confirm / reject still goes through the gate's normal path —
          escalation is a routing hint, not an approval.
        </p>
      </section>

      <section
        v-if="error"
        class="mx-5 mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900"
      >
        {{ error }}
      </section>

      <footer class="px-5 py-3 border-t border-slate-200 flex items-center justify-end gap-2">
        <button
          class="px-3 py-1.5 rounded-md text-sm border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          @click="close"
          :disabled="submitting"
        >
          Cancel
        </button>
        <button
          class="px-3 py-1.5 rounded-md text-sm font-medium bg-amber-600 text-white hover:bg-amber-500 disabled:opacity-50"
          @click="submit"
          :disabled="submitting || !canSubmit"
        >
          {{ submitting ? 'Submitting…' : 'Escalate' }}
        </button>
      </footer>
    </div>
  </div>
</template>
