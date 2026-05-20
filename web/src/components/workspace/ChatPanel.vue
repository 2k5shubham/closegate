<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { useChatStore } from '../../stores/chat';
import { useReconStore } from '../../stores/recon';
import { useSessionStore } from '../../stores/session';
import { fmtUsd } from '../../lib/format';
import { fmtDurationMs, renderMarkdown } from '../../lib/markdown';
import type { Match, PendingApproval } from '../../types';
import type { ToolCallTrace } from '../../stores/chat';

const chat = useChatStore();
const session = useSessionStore();
const recon = useReconStore();

const emit = defineEmits<{
  (e: 'review', match: Match, action: 'confirm' | 'reject', envelopeReason?: PendingApproval['envelope']['policy_violation']): void;
}>();

const draft = ref('');
const scrollEl = ref<HTMLElement | null>(null);

const placeholder = computed(() =>
  session.sessionId
    ? 'Ask about reconciliation, propose a match, request a close summary…'
    : 'Starting session…',
);

watch(
  [
    () => chat.messages.length,
    () => chat.messages.map((m) => (m.tool_traces?.length ?? 0) + m.text.length).join(','),
  ],
  () => nextTick(() => scrollEl.value?.scrollTo({ top: scrollEl.value.scrollHeight })),
);

async function send() {
  const m = draft.value.trim();
  if (!m || chat.inflight) return;
  draft.value = '';
  await chat.send(m);
}

async function reviewApproval(approval: PendingApproval, action: 'confirm' | 'reject') {
  const matchSummary = approval.envelope.match;
  if (!matchSummary) return;
  const match: Match = {
    id: matchSummary.id,
    gl_entry_id: matchSummary.gl_entry_id,
    sl_entry_ids: matchSummary.sl_entry_ids,
    match_type: matchSummary.match_type,
    source: matchSummary.source,
    state: matchSummary.state,
    amount_usd: matchSummary.amount_usd,
    amount_diff: matchSummary.amount_diff,
    proposed_by: '',
  };
  await recon.loadProposedDetail(match.id);
  emit('review', match, action, approval.envelope.policy_violation);
  chat.dismissApproval(approval.approval_id);
}

function shortToolName(name: string): string {
  // mcp__recon__confirm_match → confirm_match
  return name.replace(/^mcp__[^_]+__/, '');
}

function traceLatency(t: ToolCallTrace): string | null {
  if (!t.ended_at) return null;
  return fmtDurationMs(t.ended_at - t.started_at);
}

const statusGlyph: Record<ToolCallTrace['status'], string> = {
  pending: '○',
  ok: '✓',
  approval: '⚠',
  violation: '✗',
};

const statusClass: Record<ToolCallTrace['status'], string> = {
  pending: 'text-slate-500',
  ok: 'text-emerald-700',
  approval: 'text-amber-700',
  violation: 'text-rose-700',
};
</script>

<template>
  <!-- Self-contained flex column that fills its parent. The parent decides
       sticky/drawer/inline placement. -->
  <section class="flex flex-col bg-white h-full min-h-0">
    <header class="px-4 py-3 border-b border-slate-200 flex items-center justify-between flex-shrink-0">
      <div>
        <h2 class="font-medium text-slate-900">Reconciliation Operator</h2>
        <div v-if="session.llmActorId" class="text-[11px] text-slate-500 font-mono">
          {{ session.llmActorId }}
        </div>
      </div>
      <button
        class="text-xs text-slate-500 hover:text-slate-700 disabled:opacity-50"
        @click="chat.clear()"
        :disabled="chat.messages.length === 0"
      >
        Clear
      </button>
    </header>

    <div ref="scrollEl" class="flex-1 overflow-y-auto px-4 py-3 space-y-3 min-h-0">
      <div
        v-if="chat.messages.length === 0"
        class="text-sm text-slate-500 py-6 text-center max-w-sm mx-auto"
      >
        Try:
        <ul class="mt-2 space-y-1 text-left text-slate-700">
          <li>"Show me unmatched entries above $10,000."</li>
          <li>"Propose matches for today's unreconciled entries."</li>
          <li>"Generate a close-ready summary for the operating account."</li>
        </ul>
      </div>

      <template v-for="m in chat.messages" :key="m.id">
        <!-- User -->
        <div
          v-if="m.role === 'user'"
          class="ml-auto max-w-[85%] bg-slate-900 text-white rounded-lg px-3 py-2 text-sm whitespace-pre-wrap"
        >
          {{ m.text }}
        </div>

        <!-- Assistant: live trace + markdown text + meta -->
        <div
          v-else-if="m.role === 'assistant'"
          class="mr-auto max-w-[92%] space-y-1.5"
        >
          <!-- Live tool trace -->
          <ul
            v-if="m.tool_traces && m.tool_traces.length"
            class="space-y-0.5 text-[11px] font-mono"
          >
            <li
              v-for="t in m.tool_traces"
              :key="t.id"
              class="flex items-baseline gap-1.5"
              :class="statusClass[t.status]"
            >
              <span class="w-3 inline-block">
                <span v-if="t.status === 'pending'" class="animate-pulse">{{ statusGlyph[t.status] }}</span>
                <span v-else>{{ statusGlyph[t.status] }}</span>
              </span>
              <span class="font-semibold">{{ shortToolName(t.tool) }}</span>
              <span v-if="t.brief" class="text-slate-600 font-normal truncate">{{ t.brief }}</span>
              <span v-if="traceLatency(t)" class="ml-auto text-slate-400 text-[10px] tabular-nums flex-shrink-0">
                {{ traceLatency(t) }}
              </span>
            </li>
          </ul>

          <!-- Markdown text bubble -->
          <div
            v-if="m.text"
            class="prose-chat bg-slate-100 text-slate-900 rounded-lg px-3 py-2 text-sm"
            v-html="renderMarkdown(m.text)"
          />

          <!-- Thinking placeholder when nothing yet -->
          <div
            v-if="m.id === chat.liveMessageId && !m.text && (!m.tool_traces || m.tool_traces.length === 0)"
            class="text-xs text-slate-400 italic"
          >
            …thinking
          </div>

          <!-- Meta footer when finalized -->
          <div
            v-if="m.duration_ms !== undefined"
            class="text-[10px] text-slate-400 px-1 flex items-center gap-2 tabular-nums"
          >
            <span>{{ fmtDurationMs(m.duration_ms) }}</span>
            <span v-if="m.tool_calls">· {{ m.tool_calls }} tool {{ m.tool_calls === 1 ? 'call' : 'calls' }}</span>
            <span v-if="m.cost_usd">· ${{ m.cost_usd.toFixed(4) }}</span>
          </div>
        </div>

        <!-- System -->
        <div v-else class="text-[11px] text-slate-400 italic text-center">{{ m.text }}</div>
      </template>

      <!-- Inline approval cards -->
      <div
        v-for="a in chat.pendingApprovals"
        :key="a.approval_id"
        class="rounded-md border border-amber-300 bg-amber-50 p-3"
      >
        <div class="flex items-baseline justify-between gap-2">
          <div class="text-xs text-amber-900 font-medium">
            {{ a.reason }}
          </div>
          <div
            v-if="a.envelope.match"
            class="text-sm font-semibold tabular-nums text-amber-900"
          >
            {{ fmtUsd(a.envelope.match.amount_usd) }}
          </div>
        </div>
        <div
          v-if="a.envelope.policy_violation"
          class="text-xs text-amber-800 mt-1"
        >
          {{ a.envelope.policy_violation.rule_text }}
        </div>
        <div class="text-[10px] text-amber-600 font-mono mt-1">
          {{ a.envelope.policy_violation?.rule_source }}
        </div>
        <div class="mt-2 flex justify-end gap-2">
          <button
            class="px-2 py-1 rounded text-xs border border-amber-700 text-amber-900 hover:bg-amber-100"
            @click="reviewApproval(a, 'reject')"
          >
            Reject
          </button>
          <button
            class="px-2 py-1 rounded text-xs bg-amber-700 text-white hover:bg-amber-600"
            @click="reviewApproval(a, 'confirm')"
          >
            Review &amp; approve
          </button>
        </div>
      </div>

      <div
        v-if="chat.error"
        class="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded px-2 py-1"
      >
        {{ chat.error }}
      </div>
    </div>

    <form
      class="border-t border-slate-200 p-3 flex items-end gap-2 flex-shrink-0"
      @submit.prevent="send"
    >
      <textarea
        v-model="draft"
        rows="2"
        class="flex-1 resize-none rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
        :placeholder="placeholder"
        :disabled="chat.inflight || !session.sessionId"
        @keydown.enter.exact.prevent="send"
      ></textarea>
      <button
        type="submit"
        class="px-3 py-2 rounded-md text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
        :disabled="chat.inflight || !draft.trim() || !session.sessionId"
      >
        Send
      </button>
    </form>
  </section>
</template>

<style scoped>
.prose-chat :deep(p) { margin: 0; }
.prose-chat :deep(p + p) { margin-top: 0.5rem; }
.prose-chat :deep(strong) { font-weight: 600; }
.prose-chat :deep(em) { font-style: italic; }
.prose-chat :deep(code) {
  background: rgb(226 232 240 / 0.7);
  padding: 0 0.25rem;
  border-radius: 0.25rem;
  font-family: ui-monospace, SFMono-Regular, monospace;
  font-size: 0.85em;
}
.prose-chat :deep(pre) {
  background: rgb(15 23 42);
  color: rgb(226 232 240);
  padding: 0.75rem;
  border-radius: 0.375rem;
  overflow-x: auto;
  margin: 0.5rem 0;
  font-size: 0.8em;
}
.prose-chat :deep(pre code) {
  background: transparent;
  padding: 0;
  color: inherit;
}
.prose-chat :deep(ul),
.prose-chat :deep(ol) {
  padding-left: 1.25rem;
  margin: 0.25rem 0;
}
.prose-chat :deep(ul) { list-style: disc; }
.prose-chat :deep(ol) { list-style: decimal; }
.prose-chat :deep(li) { margin: 0.125rem 0; }
.prose-chat :deep(blockquote) {
  border-left: 3px solid rgb(148 163 184);
  padding-left: 0.75rem;
  margin: 0.5rem 0;
  color: rgb(71 85 105);
  font-style: italic;
}
.prose-chat :deep(a) {
  color: rgb(15 23 42);
  text-decoration: underline;
}
.prose-chat :deep(table) {
  border-collapse: collapse;
  margin: 0.5rem 0;
  font-size: 0.85em;
}
.prose-chat :deep(th),
.prose-chat :deep(td) {
  border: 1px solid rgb(203 213 225);
  padding: 0.25rem 0.5rem;
}
.prose-chat :deep(th) {
  background: rgb(241 245 249);
  font-weight: 600;
}
.prose-chat :deep(h1),
.prose-chat :deep(h2),
.prose-chat :deep(h3),
.prose-chat :deep(h4) {
  font-weight: 600;
  margin-top: 0.5rem;
  margin-bottom: 0.25rem;
}
.prose-chat :deep(h1) { font-size: 1.05em; }
.prose-chat :deep(h2) { font-size: 1em; }
.prose-chat :deep(h3),
.prose-chat :deep(h4) { font-size: 0.95em; }
</style>
