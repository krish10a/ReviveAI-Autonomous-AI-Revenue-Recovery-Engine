/**
 * TypeScript contracts strictly matching ReviveAI FastAPI schemas.
 * Zero fabricated fields.
 */

export interface PolicyGuardrailStat {
  rule: string;
  prevents: string;
  threshold: string;
  triggered_count: number;
  status: string;
}

export interface OverviewAnalytics {
  total_failed_payment_value: number;
  policy_actionable_value: number;
  policy_actionable_cases: number;
  actionable_recovery_rate_percent: number | null;
  cohort_recovery_ratio_percent: number | null;
  overall_recovery_rate_percent: number | null;
  remaining_unrecovered_value: number;
  policy_intervention_events: number;
  revenue_at_risk: number;
  eligible_revenue: number;
  revenue_recovered: number;
  recovery_rate_percent: number | null;
  active_cases: number;
  total_cases: number;
  recovered_cases_count: number;
  blocked_cases_count: number;
  deferred_cases_count: number;
  deferred_cases_status_count: number;
  escalated_cases_count: number;
  escalated_cases_status_count: number;
  recovery_cost: number;
  cost_per_rupee_recovered: number | null;
  cost_per_thousand_recovered: number | null;
  net_recovery: number;
  policy_denials_count: number;
  wait_decisions_count: number;
  escalation_rate_percent: number | null;
  policy_guardrails: PolicyGuardrailStat[];
  last_updated: string;
}

export interface PerformancePoint {
  date: string;
  label: string;
  failed_value: number;
  recovered_value: number;
  net_recovered: number;
  cases_count: number;
}

export interface RecentDecisionItem {
  id: number;
  case_id: number;
  customer_name: string;
  amount: number;
  proposed_action: string;
  policy_result: string;
  rule_name: string;
  reason: string | null;
  case_status: string;
  created_at: string | null;
}

export interface EnrichedCaseItem {
  id: number;
  scenario_key: string | null;
  customer_id: number;
  customer_name: string;
  customer_opted_out: boolean;
  payment_id: number;
  razorpay_payment_id: string | null;
  amount: number;
  currency: string;
  status: string | null;
  payment_status: string | null;
  payment_method: string | null;
  bank: string | null;
  error_code: string | null;
  failure_category: string | null;
  recovery_probability: number | null;
  expected_recovery: number | null;
  attempt_count: number;
  recovered_amount: number | null;
  latest_action: string | null;
  latest_action_status: string | null;
  policy_result: string | null;
  verified_net_recovered: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DashboardFeedResponse {
  range_days: number | null;
  performance_series: PerformancePoint[];
  recent_decisions: RecentDecisionItem[];
  recent_cases: EnrichedCaseItem[];
}

export interface CaseSearchResponse {
  items: EnrichedCaseItem[];
  total: number;
  page: number;
  limit: number;
  pages: number;
  status_counts: Record<string, number>;
  failure_reasons: string[];
}

export interface SystemHealthResponse {
  status: string;
  api: { status: string; version: string; latency_ms: number };
  database: { status: string; latency_ms: number; engine: string };
  ml: {
    status: string;
    is_trained: boolean;
    version: string | null;
    model: string | null;
    test_roc_auc: number | null;
    test_brier_score: number | null;
  };
  policy_engine: { status: string; rules_active: number; barrier_mode: string };
  executor: { status: string; execution_mode: string; razorpay_test_configured: boolean };
  verification: { status: string; method: string };
}

export interface CasePredictionItem {
  id: number;
  action_type: string;
  probability: number;
  confidence: number | null;
  action_cost: number;
  expected_value: number;
  model_source: "trained_ml" | "fallback_heuristic";
  model_version: string | null;
  eligible: boolean;
  policy_note: string;
  rule_violations: string[];
  created_at: string | null;
}

export interface TimelineEventItem {
  id: number;
  case_id: number;
  actor: string;
  action: string;
  input_summary: Record<string, unknown>;
  decision_summary: Record<string, unknown>;
  created_at: string | null;
}

export interface CaseDetailResponse {
  case: {
    id: number;
    scenario_key: string | null;
    amount: number;
    currency: string;
    status: string | null;
    failure_category: string | null;
    recovery_probability: number | null;
    expected_recovery: number | null;
    attempt_count: number;
    recovered_amount: number | null;
    created_at: string | null;
    updated_at: string | null;
    closed_at: string | null;
  };
  customer: {
    id: number;
    name: string;
    email: string | null;
    phone: string | null;
    opted_out: boolean;
    segment: string | null;
  };
  payment: {
    id: number;
    razorpay_payment_id: string | null;
    amount: number;
    currency: string;
    status: string | null;
    method: string | null;
    bank: string | null;
    error_code: string | null;
    error_description: string | null;
    attempt_count: number;
    created_at: string | null;
  };
  diagnosis: {
    id: number;
    category: string;
    confidence: number;
    customer_action_required: boolean;
    recommended_delay_minutes: number | null;
    source: string;
    created_at: string | null;
  } | null;
  predictions: CasePredictionItem[];
  model_status: {
    is_trained: boolean;
    source: "trained_ml" | "fallback_heuristic";
    version: string | null;
    algorithm: string | null;
  };
  policy_decision: {
    id: number;
    proposed_action: string | null;
    result: string | null;
    allowed: boolean;
    rule_name: string;
    reason: string | null;
    final_action: string | null;
    created_at: string | null;
  } | null;
  latest_action: {
    id: number;
    action_type: string | null;
    status: string | null;
    execution_mode: string | null;
    reason: string | null;
    predicted_success_probability: number | null;
    expected_value: number | null;
    scheduled_at: string | null;
    executed_at: string | null;
    verified_at: string | null;
    result: Record<string, unknown> | null;
    created_at: string | null;
  } | null;
  verification: {
    status: "verified" | "deferred" | "failed" | "pending" | "none";
    ledger: {
      id: number;
      gross_amount: number;
      action_cost: number;
      net_recovered: number;
      recovery_action: string;
      provider_reference: string | null;
      recovered_at: string | null;
    } | null;
  };
  timeline: TimelineEventItem[];
}

export interface PolicyLabSimulateRequest {
  case_id?: number | null;
  payment_amount: number;
  amount_ceiling: number;
  max_retries: number;
  retry_count: number;
  customer_opted_out: boolean;
  simulate_bank_outage: boolean;
  contact_hour_ist: number;
  last_contact_hours_ago: number | null;
  already_captured: boolean;
  case_age_hours: number;
  proposed_action: string;
}

export interface PolicyLabSimulateResponse {
  case_id: number | null;
  scenario_key: string | null;
  amount: number;
  customer_name: string;
  parameters: PolicyLabSimulateRequest;
  evaluation: {
    allowed: boolean;
    decision: "ALLOWED" | "DENIED";
    rule_violations: string[];
    passed_rules: string[];
    primary_reason: string;
    fallback_action: string | null;
    final_action: string;
  };
  pipeline_trace: Array<{ stage: string; detail: string }>;
}

export interface ExperimentRequest {
  cases_per_group: number;
  seed: number;
}

export interface ExperimentResponse {
  metadata: {
    label: string;
    is_synthetic: boolean;
    population: string;
    methodology: string;
    seed: number;
    sample_size: number;
    sample_size_per_group: number;
    ml_model_trained: boolean;
  };
  control_group: {
    strategy: string;
    eligible_revenue: number;
    recovered_revenue: number;
    recovered_cases: number;
    recovery_rate_percent: number;
    action_cost: number;
    net_recovered_revenue: number;
    cost_per_thousand_recovered: number | null;
  };
  ai_group: {
    strategy: string;
    eligible_revenue: number;
    recovered_revenue: number;
    recovered_cases: number;
    recovery_rate_percent: number;
    action_cost: number;
    net_recovered_revenue: number;
    cost_per_thousand_recovered: number | null;
    policy_denials: number;
    wait_decisions: number;
    escalated_decisions: number;
    stop_decisions: number;
  };
  impact_metrics: {
    recovery_lift_percent: number;
    recovery_lift_percentage_points: number;
    relative_lift_percent: number;
    incremental_revenue_recovered: number;
    net_incremental_revenue: number;
    ai_cost_per_rupee_recovered: number | null;
    ai_cost_per_thousand_recovered: number | null;
  };
}

export interface BatchSimulationResponse {
  status: string;
  cases_generated: number;
  case_ids: number[];
  results: Array<{ case_id: number; final_status: string | null; recovered: boolean }>;
}
