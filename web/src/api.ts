// Typed fetch wrapper around the agent service.
// Vite dev proxy forwards /api/* -> http://localhost:8000.
// All requests carry X-Session-Id when available so the human/llm actor
// pair for the session is consistent across calls.

import type {
  AgentSessionInfo,
  AnomaliesResponse,
  ApInvoiceDetail,
  ApInvoicesResponse,
  ApKpiHistoryResponse,
  ApSummary,
  AuditEvent,
  ChatResponseOut,
  CurrentUser,
  EntityOverlapAnalysis,
  EntityRegistryResponse,
  Entry,
  HealthResponse,
  ImpactReport,
  KpiHistoryResponse,
  Match,
  MatchDetail,
  PendingApproval,
  PolicySpec,
  ReconStatus,
} from './types';

export type ApiError = { error: string; status: number };

const sessionIdKey = 'closegate:session-id';

export function getSessionId(): string | null {
  return localStorage.getItem(sessionIdKey);
}

export function setSessionId(id: string): void {
  localStorage.setItem(sessionIdKey, id);
}

export function clearSessionId(): void {
  localStorage.removeItem(sessionIdKey);
}

// Paths the 401-redirect-to-login handler should NOT redirect from. These
// are read-only auth-status probes that the user widget calls; redirecting
// would cause an infinite loop.
const AUTH_PROBE_PATHS = new Set(['/auth/me']);

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type', 'application/json');
  const sid = getSessionId();
  if (sid) headers.set('X-Session-Id', sid);
  // `credentials: 'include'` makes the browser send the closegate_session
  // cookie cross-origin (needed when web + agent are on different domains
  // / ports). The agent's CORS allow_credentials=True matches this.
  const resp = await fetch(`/api${path}`, { credentials: 'include', ...init, headers });
  if (resp.status === 401 && !AUTH_PROBE_PATHS.has(path)) {
    // Agent says "no session". For browser users on a real deployment
    // this means kick off the OIDC flow; for dev/demo it usually means
    // the dev fallback didn't kick in (env != dev). Either way, sending
    // the user to /api/auth/login produces the right result — the agent
    // either redirects to the IdP or returns a 404 (header-trust mode).
    window.location.href = '/api/auth/login?next=' + encodeURIComponent(window.location.pathname);
    // Throw so the caller's promise rejects rather than resolving with
    // partial data; the redirect navigates away anyway.
    throw { error: 'authentication required', status: 401 } as ApiError;
  }
  if (!resp.ok) {
    const text = await resp.text();
    throw { error: text || resp.statusText, status: resp.status } as ApiError;
  }
  return (await resp.json()) as T;
}

// Health + environment (drives the dev-mode banner). Always-on, no auth.
export const getHealth = () => api<HealthResponse>('/healthz');

// Current-user identity (drives the user widget in the header). Returns
// `{authenticated: false}` rather than 401 when there's no session — the
// 401 redirect would loop.
export async function getCurrentUser(): Promise<CurrentUser> {
  try {
    return await api<CurrentUser>('/auth/me');
  } catch (e) {
    const err = e as ApiError;
    if (err.status === 401) return { authenticated: false };
    throw e;
  }
}

export const signOut = () =>
  fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });

// Read-only proxies.
export const getStatus = () => api<ReconStatus>('/status');
export const getPolicy = () => api<PolicySpec>('/policy');
export const getExceptions = () =>
  api<{ total: number; offset: number; items: Entry[]; next_offset: number | null }>('/exceptions');
export const getMatchesByState = (state: string) =>
  api<{ state: string; total: number; items: Match[]; next_offset: number | null }>(
    `/matches/${state}`,
  );
export const getMatch = (id: string) => api<MatchDetail>(`/match/${id}`);
export const getEntry = (id: string) => api<Entry>(`/entries/${id}`);
export interface AuditQuery {
  since?: string;        // ISO-8601 inclusive
  until?: string;        // ISO-8601 exclusive
  actor_id?: string;
  event_type?: string;
  limit?: number;
}
export const getAudit = (q: AuditQuery = {}) => {
  const params = new URLSearchParams();
  if (q.since) params.set('since', q.since);
  if (q.until) params.set('until', q.until);
  if (q.actor_id) params.set('actor_id', q.actor_id);
  if (q.event_type) params.set('event_type', q.event_type);
  if (q.limit !== undefined) params.set('limit', String(q.limit));
  const qs = params.toString();
  return api<{ items: AuditEvent[]; total?: number; filters?: Record<string, unknown> }>(
    qs ? `/audit?${qs}` : '/audit',
  );
};
export const getAuditForMatch = (matchId: string) =>
  api<{ match_id: string; items: AuditEvent[] }>(`/audit/match/${matchId}`);

// AP 3-way match (M3.5).
export const getApSummary = () => api<ApSummary>('/ap/summary');
export const getApInvoices = () => api<ApInvoicesResponse>('/ap/invoices');
export const getApInvoice = (invoiceId: string) =>
  api<ApInvoiceDetail>(`/ap/invoice/${encodeURIComponent(invoiceId)}`);
export const getApKpiHistory = () => api<ApKpiHistoryResponse>('/ap/kpi-history');

export const apInvoiceMatch = (
  invoiceId: string,
  sessionId: string,
  poId: string | null = null,
) =>
  api<unknown>(`/ap/invoice/${encodeURIComponent(invoiceId)}/match`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, po_id: poId }),
  });

export const apInvoiceApprove = (
  invoiceId: string,
  sessionId: string,
  rationale: string,
) =>
  api<unknown>(`/ap/invoice/${encodeURIComponent(invoiceId)}/approve`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, rationale }),
  });

// Multi-tz close-overlap (M2.4).
export const getEntityOverlap = () => api<EntityOverlapAnalysis>('/entity-overlap');

// Entity registry + KPI history (Phase A — M2 polish).
export const getEntities = () => api<EntityRegistryResponse>('/entities');
export const getKpiHistory = () => api<KpiHistoryResponse>('/kpi-history');

// Anomaly signals (M2.5).
export const getAnomalies = () => api<AnomaliesResponse>('/anomalies');

// Manager escalation (M2.6).
export interface EscalationRecord {
  id: string;
  match_id: string;
  escalated_by: string;
  escalated_to: string | null;
  reason: string;
  status: string;
  created_at_utc: string;
  resolved_at_utc: string | null;
  resolved_by: string | null;
}

export const escalateMatch = (
  matchId: string,
  sessionId: string,
  reason: string,
  escalatedTo: string | null = null,
) =>
  api<unknown>(`/matches/${matchId}/escalate`, {
    method: 'POST',
    body: JSON.stringify({
      session_id: sessionId,
      reason,
      escalated_to: escalatedTo,
    }),
  });

export const listEscalations = (escalatedTo?: string) => {
  const qs = escalatedTo ? `?escalated_to=${encodeURIComponent(escalatedTo)}` : '';
  return api<{ total: number; items: EscalationRecord[] }>(`/escalations${qs}`);
};

export const resolveEscalation = (
  escalationId: string,
  sessionId: string,
  resolution: 'RESOLVED_CONFIRM' | 'RESOLVED_REJECT' | 'WITHDRAWN',
) =>
  api<unknown>(`/escalations/${encodeURIComponent(escalationId)}/resolve`, {
    method: 'PATCH',
    body: JSON.stringify({ session_id: sessionId, resolution }),
  });

// Sessions.
export const createSession = () => api<AgentSessionInfo>('/sessions', { method: 'POST' });

// Chat (non-streaming; used by tests/CLI).
export const sendChat = (sessionId: string, message: string) =>
  api<ChatResponseOut>('/chat', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, message }),
  });

// Chat (streaming via SSE — fetch+ReadableStream because EventSource is GET-only).
export type StreamEvent =
  | { event: 'started'; turn_number: number }
  | { event: 'text'; text: string }
  | { event: 'tool_use'; id: string; tool: string; input: Record<string, unknown> }
  | { event: 'tool_result'; id: string; ok: boolean; brief: string; requires_human_approval: boolean }
  | { event: 'approval'; approval_id: string; match_id: string; reason: string; envelope: PendingApproval['envelope'] }
  | {
      event: 'done';
      duration_ms: number;
      tool_calls: number;
      cost_usd: number | null;
      pending_approvals: PendingApproval[];
      final_text: string;
    }
  | { event: 'error'; message: string };

export async function* sendChatStream(
  sessionId: string,
  message: string,
): AsyncGenerator<StreamEvent, void, void> {
  const sid = getSessionId();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (sid) headers['X-Session-Id'] = sid;
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify({ session_id: sessionId, message }),
  });
  if (!resp.ok || !resp.body) {
    const text = await resp.text();
    throw { error: text || resp.statusText, status: resp.status } as ApiError;
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  // SSE: frames are separated by a blank line. Servers may emit CRLF
  // (sse-starlette does) or LF. Normalize to LF so the rest of the parser
  // can use a single separator.
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
    let idx;
    while ((idx = buf.indexOf('\n\n')) !== -1) {
      const frame = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      // Each frame is one or more "key: value" lines; we care about `data:`.
      const dataLines = frame
        .split('\n')
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trim());
      if (!dataLines.length) continue;
      const payload = dataLines.join('\n');
      try {
        yield JSON.parse(payload) as StreamEvent;
      } catch {
        // ignore non-JSON frames
      }
    }
  }
}

// Human-actor mutations. The agent service uses the session's human_actor_id
// when calling engine MCP; SoD passes since it's not the LLM actor.
export const confirmMatch = (matchId: string, sessionId: string, rationale: string) =>
  api<unknown>(`/matches/${matchId}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, rationale }),
  });

export const rejectMatch = (matchId: string, sessionId: string, rationale: string) =>
  api<unknown>(`/matches/${matchId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, rationale }),
  });

// Approvals (pending, per session).
export const getApprovals = (sessionId?: string) =>
  api<{ items: PendingApproval[] }>(
    `/approvals${sessionId ? `?session_id=${sessionId}` : ''}`,
  );

// Telemetry (Advanced tab).
export const getSessionMessages = (sessionId: string) =>
  api<{ items: Array<{ role: string; content: unknown; ts: string }> }>(
    `/sessions/${sessionId}/messages`,
  );
export const getSessionTraces = (sessionId: string) =>
  api<{ items: Array<Record<string, unknown>> }>(`/sessions/${sessionId}/traces`);

// Advanced tab — entries pagination.
export const getEntries = (offset = 0) =>
  api<{ total: number; offset: number; limit: number; next_offset: number | null; items: Entry[] }>(
    `/entries${offset ? `?offset=${offset}` : ''}`,
  );

// Page through the paginated entries endpoint and return everything. The seed
// is 153 entries; this is fine to do client-side. Used by OperationsTimeline.
export async function getAllEntries(): Promise<Entry[]> {
  const out: Entry[] = [];
  let offset: number | null = 0;
  while (offset !== null) {
    const r = await getEntries(offset);
    out.push(...r.items);
    offset = r.next_offset;
  }
  return out;
}

// Advanced tab — MCP introspection.
export interface McpToolInfo {
  name: string;
  description: string;
  input_schema: { properties?: Record<string, { type?: string; title?: string }>; required?: string[] };
}
export interface McpResourceInfo {
  uri: string;
  name: string;
  description: string;
}
export interface McpResourceTemplateInfo {
  uri_template: string;
  name: string;
  description: string;
}
export const getMcpTools = () => api<{ tools: McpToolInfo[] }>('/mcp/tools');
export const getMcpResources = () =>
  api<{ resources: McpResourceInfo[]; templates: McpResourceTemplateInfo[] }>('/mcp/resources');

export const callMcpTool = (tool: string, args: Record<string, unknown>, actorId?: string) =>
  api<unknown>('/mcp/call', {
    method: 'POST',
    body: JSON.stringify({ tool, args, actor_id: actorId }),
  });
export const readMcpResource = (uri: string, actorId?: string) =>
  api<unknown>('/mcp/read', {
    method: 'POST',
    body: JSON.stringify({ uri, actor_id: actorId }),
  });

// Eval results.
export interface EvalDimension {
  name: string;
  status: 'OK' | 'FAIL' | 'SKIPPED';
  analysis?: string;
  // Dimension-specific fields:
  macro_f1?: number;
  n_cases?: number;
  per_class?: Record<string, { precision: number; recall: number; f1: number }>;
  confusion_matrix?: Record<string, Record<string, number>>;
  n_scenarios?: number;
  n_passed?: number;
  pass_rate?: number;
  by_category?: Record<string, { n: number; pass: number; flag_exception?: number }>;
  scenarios?: Array<{
    id: string;
    category: string;
    description: string;
    expected_outcome: string;
    actual_outcome: string;
    passed: boolean;
  }>;
  by_op_ms?: Record<
    string,
    { n: number; mean: number; p50: number; p95: number; p99: number; min: number; max: number }
  >;
  matches_per_sec_engine?: number;
  matches_per_run_mean?: number;
  n_recon_runs?: number;
  n_prompts?: number;
  n_prompts_authored?: number;
  reason?: string;
}

export interface EvalReport {
  run: { timestamp: string; model: string; seed_dir: string };
  dimensions: EvalDimension[];
}

export const getEvalLatest = () => api<EvalReport>('/eval/latest');
export const getEvalRuns = () => api<{ runs: string[] }>('/eval/runs');

// Impact / ROI calculator (M7 — F.3). The endpoint runs deterministic
// impact-calc under the hood and is cached server-side; safe to call on
// every slider tick.
export interface ImpactCalcQuery {
  pack: string;
  fte_count: number;
  hourly_rate_usd: number | string;
  close_days: number;
}

export const getImpactCalc = (q: ImpactCalcQuery) => {
  const params = new URLSearchParams({
    pack: q.pack,
    fte_count: String(q.fte_count),
    hourly_rate_usd: String(q.hourly_rate_usd),
    close_days: String(q.close_days),
  });
  return api<ImpactReport>(`/impact-calc?${params.toString()}`);
};
