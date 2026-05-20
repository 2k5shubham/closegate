// Chat store: streamed message history with live tool-call tracing.

import { defineStore } from 'pinia';
import { ref } from 'vue';
import * as api from '../api';
import type { PendingApproval } from '../types';
import { useSessionStore } from './session';

export interface ToolCallTrace {
  id: string;
  tool: string;
  input: Record<string, unknown>;
  status: 'pending' | 'ok' | 'approval' | 'violation';
  brief?: string;
  started_at: number;
  ended_at?: number;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant' | 'system';
  text: string;
  ts: number;
  // Assistant-only metadata, displayed inline.
  duration_ms?: number;
  tool_calls?: number;
  cost_usd?: number | null;
  // Live trace (populated during streaming, frozen on `done`).
  tool_traces?: ToolCallTrace[];
}

export const useChatStore = defineStore('chat', () => {
  const messages = ref<ChatMessage[]>([]);
  const pendingApprovals = ref<PendingApproval[]>([]);
  const inflight = ref(false);
  const error = ref<string | null>(null);

  // The currently-streaming assistant message id (so the panel can highlight it).
  const liveMessageId = ref<number | null>(null);

  let nextId = 1;

  function _nextLiveAssistant(): ChatMessage {
    const m: ChatMessage = {
      id: nextId++,
      role: 'assistant',
      text: '',
      ts: Date.now(),
      tool_traces: [],
    };
    messages.value.push(m);
    liveMessageId.value = m.id;
    return m;
  }

  function _findLive(): ChatMessage | null {
    if (liveMessageId.value === null) return null;
    return messages.value.find((m) => m.id === liveMessageId.value) ?? null;
  }

  function appendUser(text: string) {
    messages.value.push({ id: nextId++, role: 'user', text, ts: Date.now() });
  }

  function appendSystem(text: string) {
    messages.value.push({ id: nextId++, role: 'system', text, ts: Date.now() });
  }

  async function send(message: string) {
    const session = useSessionStore();
    if (!session.sessionId) {
      error.value = 'no session';
      return;
    }
    appendUser(message);
    inflight.value = true;
    error.value = null;

    // Fresh assistant bubble that grows as events arrive.
    const live = _nextLiveAssistant();

    try {
      for await (const evt of api.sendChatStream(session.sessionId, message)) {
        const m = _findLive();
        if (!m) break;
        switch (evt.event) {
          case 'started':
            break;
          case 'text':
            m.text = m.text ? `${m.text}\n\n${evt.text}` : evt.text;
            break;
          case 'tool_use':
            m.tool_traces = [
              ...(m.tool_traces ?? []),
              {
                id: evt.id,
                tool: evt.tool,
                input: evt.input,
                status: 'pending',
                started_at: Date.now(),
              },
            ];
            break;
          case 'tool_result': {
            const traces = m.tool_traces ?? [];
            const idx = traces.findIndex((t) => t.id === evt.id);
            if (idx >= 0) {
              traces[idx] = {
                ...traces[idx],
                status: evt.requires_human_approval
                  ? 'approval'
                  : evt.brief.startsWith('policy_violation')
                    ? 'violation'
                    : 'ok',
                brief: evt.brief,
                ended_at: Date.now(),
              };
              m.tool_traces = [...traces];
            }
            break;
          }
          case 'approval':
            pendingApprovals.value = [
              ...pendingApprovals.value,
              {
                approval_id: evt.approval_id,
                match_id: evt.match_id,
                reason: evt.reason,
                envelope: evt.envelope,
              },
            ];
            break;
          case 'done':
            m.duration_ms = evt.duration_ms;
            m.tool_calls = evt.tool_calls;
            m.cost_usd = evt.cost_usd;
            if (!m.text && evt.final_text) m.text = evt.final_text;
            liveMessageId.value = null;
            break;
          case 'error':
            error.value = evt.message;
            appendSystem(`error: ${evt.message}`);
            liveMessageId.value = null;
            break;
        }
      }
      if (liveMessageId.value !== null) liveMessageId.value = null;
    } catch (e: unknown) {
      const msg = (e as { error?: string }).error ?? 'chat failed';
      error.value = msg;
      appendSystem(`error: ${msg}`);
      liveMessageId.value = null;
    } finally {
      inflight.value = false;
      // Drop the empty bubble if we never got any content.
      const m = messages.value.find((x) => x.id === live.id);
      if (m && !m.text && (!m.tool_traces || m.tool_traces.length === 0)) {
        messages.value = messages.value.filter((x) => x.id !== live.id);
      }
    }
  }

  function dismissApproval(approvalId: string) {
    pendingApprovals.value = pendingApprovals.value.filter((a) => a.approval_id !== approvalId);
  }

  function clear() {
    messages.value = [];
    pendingApprovals.value = [];
    error.value = null;
  }

  return {
    messages,
    pendingApprovals,
    inflight,
    error,
    liveMessageId,
    appendUser,
    appendSystem,
    send,
    dismissApproval,
    clear,
  };
});
