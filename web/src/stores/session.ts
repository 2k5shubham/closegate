// Session store. Creates/restores the agent session ID + actor pair.
// On first load: try restoring from localStorage; otherwise create a new session.

import { defineStore } from 'pinia';
import { ref } from 'vue';
import * as api from '../api';
import type { AgentSessionInfo } from '../types';

export const useSessionStore = defineStore('session', () => {
  const sessionId = ref<string | null>(api.getSessionId());
  const humanActorId = ref<string | null>(null);
  const llmActorId = ref<string | null>(null);
  const model = ref<string | null>(null);
  const error = ref<string | null>(null);

  function adopt(s: AgentSessionInfo) {
    sessionId.value = s.session_id;
    humanActorId.value = s.human_actor_id;
    llmActorId.value = s.llm_actor_id;
    model.value = s.model;
    api.setSessionId(s.session_id);
  }

  async function ensure() {
    error.value = null;
    if (sessionId.value) return;
    try {
      const s = await api.createSession();
      adopt(s);
    } catch (e: unknown) {
      const msg = (e as { error?: string }).error ?? 'unknown error';
      error.value = `could not create session: ${msg}`;
    }
  }

  async function reset() {
    api.clearSessionId();
    sessionId.value = null;
    humanActorId.value = null;
    llmActorId.value = null;
    await ensure();
  }

  return { sessionId, humanActorId, llmActorId, model, error, adopt, ensure, reset };
});
