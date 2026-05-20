<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import ChatPanel from './ChatPanel.vue';
import { useChatStore } from '../../stores/chat';
import type { Match, PendingApproval } from '../../types';

const chat = useChatStore();

const emit = defineEmits<{
  (e: 'review', match: Match, action: 'confirm' | 'reject', envelopeReason?: PendingApproval['envelope']['policy_violation']): void;
}>();

const open = ref(false);

function toggle() {
  open.value = !open.value;
}

function close() {
  open.value = false;
}

// Auto-open on a brand-new pending approval so the user sees it.
watch(
  () => chat.pendingApprovals.length,
  (n, prev) => {
    if (n > prev) open.value = true;
  },
);

function onKey(ev: KeyboardEvent) {
  if (ev.key === 'Escape' && open.value) close();
}
onMounted(() => window.addEventListener('keydown', onKey));
onBeforeUnmount(() => window.removeEventListener('keydown', onKey));

const badgeCount = computed(() => chat.pendingApprovals.length);

function onReview(
  match: Match,
  action: 'confirm' | 'reject',
  envelopeReason?: PendingApproval['envelope']['policy_violation'],
) {
  // Forward but keep the drawer open; modal sits on top (z-50 > z-40).
  emit('review', match, action, envelopeReason);
}
</script>

<template>
  <!-- Floating launcher (fixed bottom-right) -->
  <button
    type="button"
    class="fixed bottom-6 right-6 z-30 group flex items-center gap-2 pl-4 pr-5 py-3 rounded-full bg-slate-900 text-white shadow-lg hover:bg-slate-800 hover:shadow-xl transition"
    :class="{ 'opacity-0 pointer-events-none': open }"
    aria-label="Open Reconciliation Operator chat"
    @click="toggle"
  >
    <span class="relative inline-flex w-5 h-5 items-center justify-center">
      <!-- Chat bubble glyph -->
      <svg viewBox="0 0 20 20" class="w-5 h-5 fill-current" aria-hidden="true">
        <path d="M2 4a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H8l-4 4v-4H4a2 2 0 0 1-2-2V4Z"/>
      </svg>
      <span
        v-if="badgeCount > 0"
        class="absolute -top-1 -right-1 min-w-[1rem] h-4 px-1 rounded-full bg-amber-500 text-[10px] font-bold text-white grid place-items-center animate-pulse"
      >
        {{ badgeCount }}
      </span>
    </span>
    <span class="text-sm font-medium">Operator</span>
    <span
      v-if="chat.inflight"
      class="text-[10px] uppercase tracking-wide bg-emerald-500/30 px-1.5 py-0.5 rounded"
    >live</span>
  </button>

  <!-- Backdrop -->
  <Transition
    enter-active-class="transition-opacity duration-200 ease-out"
    enter-from-class="opacity-0"
    enter-to-class="opacity-100"
    leave-active-class="transition-opacity duration-150 ease-in"
    leave-from-class="opacity-100"
    leave-to-class="opacity-0"
  >
    <div
      v-if="open"
      class="fixed inset-0 z-30 bg-slate-900/30 backdrop-blur-[2px]"
      @click="close"
      aria-hidden="true"
    />
  </Transition>

  <!-- Drawer (slides in from the right) -->
  <Transition
    enter-active-class="transition-transform duration-200 ease-out"
    enter-from-class="translate-x-full"
    enter-to-class="translate-x-0"
    leave-active-class="transition-transform duration-150 ease-in"
    leave-from-class="translate-x-0"
    leave-to-class="translate-x-full"
  >
    <aside
      v-if="open"
      class="fixed top-0 right-0 z-40 h-screen w-full sm:w-[480px] bg-white shadow-2xl border-l border-slate-200 flex flex-col"
      role="dialog"
      aria-label="Reconciliation Operator"
    >
      <!-- Slim drawer header strip with close. Internal ChatPanel keeps its own header below. -->
      <div class="flex items-center justify-between px-3 py-2 border-b border-slate-100 flex-shrink-0">
        <span class="text-[11px] uppercase tracking-wide text-slate-400">Operator chat</span>
        <button
          type="button"
          class="text-slate-400 hover:text-slate-700 rounded p-1 -mr-1"
          aria-label="Close"
          @click="close"
        >
          <svg viewBox="0 0 20 20" class="w-4 h-4 fill-current"><path d="M5.3 4.3a1 1 0 0 0-1.4 1.4L8.6 10l-4.7 4.3a1 1 0 1 0 1.4 1.4L10 11l4.3 4.7a1 1 0 1 0 1.4-1.4L11.4 10l4.3-4.3a1 1 0 0 0-1.4-1.4L10 9 5.3 4.3Z"/></svg>
        </button>
      </div>
      <div class="flex-1 min-h-0">
        <ChatPanel @review="onReview" />
      </div>
    </aside>
  </Transition>
</template>
