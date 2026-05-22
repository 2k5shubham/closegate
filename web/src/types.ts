// Shared types mirroring the agent service responses.

export type Side = 'GL' | 'SL';

export type EntryState = 'UNMATCHED' | 'PROPOSED_MATCH' | 'CONFIRMED' | 'EXCEPTION';

export type MatchState = 'PROPOSED_MATCH' | 'CONFIRMED' | 'REJECTED' | 'EXCEPTION';

export type MatchType = 'exact_match' | 'fuzzy_match' | 'multi_to_one';

export type MatchSource = 'engine' | 'llm' | 'human';

export interface Entry {
  entry_id: string;
  side: Side;
  account_code: string;
  account_name?: string;
  amount: number;
  currency: 'USD' | 'EUR';
  counterparty?: string | null;
  reference?: string | null;
  ts: string;
  state: EntryState;
}

export interface Match {
  id: string;
  gl_entry_id: string;
  sl_entry_ids: string[];
  match_type: MatchType;
  source: MatchSource;
  state: MatchState;
  amount_usd: number;
  amount_diff: number;
  proposed_by: string;
}

export interface MatchDetail extends Match {
  gl: Entry | null;
  sl: Entry[];
}

export interface ReconStatus {
  as_of: string;
  entries_by_state: Partial<Record<EntryState, number>>;
  matches_by_state: Partial<Record<MatchState, number>>;
  gl_total_exposure_usd: number;
  oldest_open_gl_entries: Array<{
    entry_id: string;
    account: string;
    amount: number;
    currency: string;
    ts: string;
    state: EntryState;
  }>;
}

export interface PolicyViolation {
  reason: string;
  rule_text: string;
  rule_source: string;
  actor?: string;
}

export interface AuditEvent {
  id: number;
  ts: string;
  actor_id: string;
  event_type: string;
  match_id: string | null;
  entry_id: string | null;
  rationale: string | null;
  payload: Record<string, unknown> | null;
}

export interface AgentSessionInfo {
  session_id: string;
  human_actor_id: string;
  llm_actor_id: string;
  model: string;
}

export interface PendingApproval {
  approval_id: string;
  match_id: string;
  reason: string;
  envelope: {
    requires_human_approval?: boolean;
    policy_violation?: PolicyViolation;
    match?: {
      id: string;
      gl_entry_id: string;
      sl_entry_ids: string[];
      match_type: MatchType;
      amount_usd: number;
      amount_diff: number;
      source: MatchSource;
      state: MatchState;
    };
  };
}

export interface ChatResponseOut {
  response: string;
  pending_approvals: PendingApproval[];
  tool_calls: Array<{ tool: string; input: Record<string, unknown>; id: string }>;
  duration_ms: number;
  total_cost_usd: number | null;
}

// ===========================================================================
// Entity registry (Phase A — M2 polish)
// ===========================================================================

export interface EntityRegistryEntry {
  entity_id: string;
  name: string;
  timezone: string;
  cutoff_time?: string;
  base_currency?: string;
  calendar?: string;
}

export interface EntityRegistryResponse {
  total: number;
  items: EntityRegistryEntry[];
}

// ===========================================================================
// KPI history (Phase A — M2 polish; sparklines)
// ===========================================================================

export interface KpiPeriod {
  period: string;          // YYYY-MM
  confirmed: number;
  proposed: number;
  exposure_usd: string;    // Decimal canonical string
}

export interface KpiHistoryResponse {
  periods: KpiPeriod[];
}

// ===========================================================================
// AP-native KPI history (M3.5)
// ===========================================================================

export interface ApKpiPeriod {
  period: string;            // YYYY-MM
  invoice_count: number;
  pending_approvals: number;
  exceptions: number;
  aging_0_30: number;
  aging_30_60: number;
  aging_60_plus: number;
  dpo: number | null;        // null when no settles in the period
  exposure_usd: string;      // Decimal canonical string
}

export interface ApKpiHistoryResponse {
  periods: ApKpiPeriod[];
}

// ===========================================================================
// Health / environment (drives the dev banner)
// ===========================================================================

export type Environment = 'dev' | 'staging' | 'prod';

export interface HealthResponse {
  status: 'ok' | 'degraded' | 'down';
  environment: Environment;
  version: string;
  mcp_pool?: Record<string, unknown>;
}

// ===========================================================================
// Current-user (SSO + actor identity)
// ===========================================================================

export interface CurrentUser {
  authenticated: boolean;
  actor_id?: string;
  display_name?: string;
  claims?: Record<string, unknown>;
  backend?: 'header-trust' | 'oidc';
  expires_at?: number;  // unix seconds (OIDC only)
}

// ===========================================================================
// Anomaly signals (M2.5)
// ===========================================================================

export type AnomalySeverity = 'HIGH' | 'MEDIUM' | 'LOW';

export interface AnomalySignal {
  signal: string;
  severity: AnomalySeverity;
  explanation: string;
  linked_entry_ids: string[];
  linked_account_codes: string[];
  evidence: Record<string, unknown>;
}

export interface AnomaliesResponse {
  as_of: string;
  materiality_threshold_usd: string;
  sensitive_accounts: string[];
  total: number;
  signals: AnomalySignal[];
}

// ===========================================================================
// Multi-tz close-overlap (M2.4)
// ===========================================================================

export interface EntityCloseInstant {
  entity_id: string;
  name: string;
  timezone: string;
  cutoff_time: string;
  close_at_utc: string;       // ISO 8601 with explicit offset
}

export interface EntityOverlapWindow {
  earliest_close: string;
  latest_close: string;
  duration_hours: number;
  entities_already_closed: string[];
  entities_still_open: string[];
  straddles_utc_midnight: boolean;
}

export interface EntityOverlapAnalysis {
  period_end_date: string;
  has_overlap: boolean;
  entity_closes: EntityCloseInstant[];
  overlap_windows: EntityOverlapWindow[];
}

// ===========================================================================
// AP 3-way match (M3.5)
//
// Decimal discipline: every monetary field is a string on the wire.
// Frontend wraps in Dinero.js / big.js for arithmetic; never use
// JS `number` for amounts. Quantities are also strings (partial-unit
// invoices for prorated SaaS or weighted commodities).
// ===========================================================================

export type MatchOutcome =
  | 'OK'
  | 'PRICE_VARIANCE'
  | 'QUANTITY_VARIANCE'
  | 'PO_NOT_FOUND'
  | 'GR_NOT_FOUND'
  | 'VENDOR_MISMATCH'
  | 'VENDOR_BANK_CHANGE';

export type InvoiceState =
  | 'RECEIVED'
  | 'CODED'
  | 'MATCHED'
  | 'APPROVED_FOR_PAYMENT'
  | 'PAID'
  | 'DISPUTED'
  | 'REJECTED';

export type POState =
  | 'DRAFT'
  | 'APPROVED'
  | 'PARTIALLY_RECEIVED'
  | 'FULLY_RECEIVED'
  | 'CLOSED'
  | 'CANCELLED';

export type GRState = 'RECORDED' | 'RECONCILED' | 'DISCREPANT';

export interface ApInvoiceLine {
  line_no: number;
  po_line_no: number | null;
  sku: string;
  description: string;
  quantity: string;          // Decimal as string
  unit_price: string;        // Decimal as string
  currency: string;
  total: string;             // Decimal as string
  gl_account_code: string | null;
}

export interface ApPOLine {
  line_no: number;
  sku: string;
  description: string;
  quantity: string;
  unit_price: string;
  currency: string;
  total: string;
}

export interface ApGRLine {
  line_no: number;
  po_line_no: number;
  sku: string;
  quantity_received: string;
}

export interface ApInvoice {
  invoice_id: string;
  invoice_number: string;
  vendor_id: string;
  vendor_name: string;
  po_id: string | null;
  invoice_date: string;
  received_at: string;
  due_date: string | null;
  state: InvoiceState;
  lines: ApInvoiceLine[];
  currency: string;
  total: string;
  bank_iban: string | null;
  bank_swift: string | null;
  entity_id: string | null;
}

export interface ApPurchaseOrder {
  po_id: string;
  vendor_id: string;
  vendor_name: string;
  issued_at: string;
  requested_by: string;
  approved_by: string | null;
  state: POState;
  lines: ApPOLine[];
  currency: string;
  total: string;
  entity_id: string | null;
}

export interface ApGoodsReceipt {
  gr_id: string;
  po_id: string;
  received_at: string;
  received_by: string;
  state: GRState;
  lines: ApGRLine[];
}

export interface ApVendorMaster {
  vendor_id: string;
  name: string;
  bank_iban: string | null;
  bank_swift: string | null;
  last_changed_by: string | null;
  last_changed_at: string | null;
}

export interface ApThreeWayMatch {
  match_id: string;
  invoice_id: string;
  po_id: string;
  gr_ids: string[];
  outcome: MatchOutcome;
  proposed_by: string;
  proposed_at: string;
  rationale: string | null;
  confidence: string | null;     // Decimal as string
  variances: Record<string, string>;
}

export interface ApInvoiceQueueItem {
  invoice_id: string;
  invoice_number: string;
  vendor_id: string;
  vendor_name: string;
  po_id: string | null;
  state: InvoiceState;
  currency: string;
  total: string;
  line_count: number;
  received_at: string;
  entity_id: string | null;
  latest_match: {
    match_id: string;
    outcome: MatchOutcome;
    rationale: string | null;
    proposed_by: string;
    proposed_at: string;
  } | null;
}

export interface ApInvoicesResponse {
  total: number;
  items: ApInvoiceQueueItem[];
}

export interface ApSummary {
  counts_by_kind_and_state: Record<string, Record<string, number>>;
  match_outcomes: Partial<Record<MatchOutcome, number>>;
  total_invoices: number;
  total_matches: number;
}

export interface ApInvoiceDetail {
  invoice: ApInvoice;
  purchase_order: ApPurchaseOrder | null;
  goods_receipts: ApGoodsReceipt[];
  vendor_master: ApVendorMaster | null;
  latest_match: ApThreeWayMatch | null;
  match_history: ApThreeWayMatch[];
  error?: string;
}

export interface ApBatchResult {
  invoice_id: string;
  ok: boolean;
  outcome?: MatchOutcome;       // match action
  state?: InvoiceState;          // approve action
  requires_human_approval?: boolean;
  policy_violation?: {
    reason: string;
    rule_text: string;
    rule_source: string;
    tier?: string;
    blocked_actor?: string;
  };
  error?: string;
}

// ===========================================================================
// Impact / ROI calculator (M7 — F.3)
//
// Mirrors `closegate_engine.impact.ImpactReport.to_dict()`. Decimal-valued
// figures are strings on the wire (use Number() only for display).
// ===========================================================================

export interface ImpactCitation {
  key?: string;
  claim: string;
  source: string;
  url?: string | null;
  publication_date?: string | null;
}

export interface ImpactInputs {
  pack: string;
  fte_count: number;
  hourly_rate_usd: string;
  close_days: number;
  manual_minutes_per_exception: number;
  automatable_fraction: number;
}

export interface ImpactPackFacts {
  gl_count: number;
  sl_count: number;
  total_entries: number;
  entity_count: number;
  entities: string[];
  currencies: string[];
}

export interface ImpactTimeSavings {
  exception_count_per_close: number;
  manual_hours_per_close: string;
  automatable_hours_per_close: string;
  hours_saved_per_year: string;
  hours_saved_per_fte_per_month: string;
}

export interface ImpactCost {
  llm_cost_per_year_usd: string;
  infra_cost_per_year_usd: string;
  total_cost_per_year_usd: string;
}

export interface ImpactRoi {
  annual_dollars_saved: string;
  roi_pct: string;
  payback_months: string;
}

export interface ImpactSoc2Evidence {
  audit_events_per_close_estimate: number;
  sweeper_runs_per_year: number;
  eval_runs_per_year: number;
  policy_yaml_versions_min: number;
}

export interface ImpactReport {
  inputs: ImpactInputs;
  pack_facts: ImpactPackFacts;
  time_savings: ImpactTimeSavings;
  cost: ImpactCost;
  roi: ImpactRoi;
  soc2_evidence: ImpactSoc2Evidence;
  citations: ImpactCitation[];
}

export interface PolicySpec {
  version: string;
  description: string;
  override_policy: string;
  constraint_hard_rules: string[];
  strategies: Array<{
    name: MatchType;
    description: string;
    auto_confirm: boolean;
    auto_confirm_limit_usd?: number;
    notes?: string;
  }>;
  materiality_threshold_usd: number;
  always_human_accounts: string[];
  fuzzy_amount_tolerance_usd: number;
  fuzzy_amount_tolerance_pct: number;
  multi_sum_tolerance_usd: number;
  aged_exception_business_days: number;
}
