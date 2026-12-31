/**
 * Exact TypeScript mirrors of FastAPI Pydantic schemas in backend/app/schemas/transaction.py
 */

export type TransactionType =
  | "CASH_IN"
  | "CASH_OUT"
  | "DEBIT"
  | "PAYMENT"
  | "TRANSFER";

export type RiskClassification = "LOW_RISK" | "HIGH_RISK";

export interface TransactionRequest {
  transaction_type: TransactionType;
  amount: number;
  oldbalance_org: number;
  hour?: number | null;
  step?: number | null;
}

export interface FeatureContribution {
  feature: string;
  shap_value: number;
  feature_value: number;
}

export interface PredictionExplanation {
  base_value_log_odds: number;
  shap_sum_log_odds: number;
  final_margin_log_odds: number;
  contributions: FeatureContribution[];
  note: string;
}

export interface PredictionResponse {
  raw_score: number;
  calibrated_risk_score: number;
  risk_classification: RiskClassification;
  is_flagged: boolean;
  threshold_used: number;
  model_version: string;
  calibration_method: string;
  disclaimer: string;
  explanation?: PredictionExplanation | null;
  transaction_id?: number | null;
  persisted?: boolean;
}

export interface BatchFailureDetail {
  index: number;
  reason: string;
}

export interface BatchPredictionRequest {
  transactions: TransactionRequest[];
}

export interface BatchPredictionResponse {
  count: number;
  flagged_count: number;
  persisted_count?: number;
  persistence_failures?: BatchFailureDetail[];
  threshold_used: number;
  model_version: string;
  calibration_method: string;
  predictions: PredictionResponse[];
}

export interface HealthResponse {
  status: string;
  app_name: string;
  app_version: string;
  model_loaded: boolean;
  database_connected: boolean;
  model_version: string;
  environment: string;
}

export interface TransactionRecord {
  id: number;
  transaction_type: string;
  amount: number;
  oldbalance_org: number;
  transaction_hour: number;
  calibrated_risk_score: number;
  raw_model_score: number;
  prediction_classification: string;
  threshold_used: number;
  model_version: string;
  source: string;
  created_at: string;
}

export interface PaginatedTransactionsResponse {
  items: TransactionRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface FraudAlertRecord {
  alert_id: number;
  transaction_id: number;
  risk_score: number;
  alert_status: string;
  created_at: string;
}

export interface PaginatedAlertsResponse {
  items: FraudAlertRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DashboardStatsResponse {
  total_transactions: number;
  high_risk_count: number;
  low_risk_count: number;
  flagged_rate_pct: number;
  open_alerts: number;
  average_risk_score: number;
  transactions_by_type: Record<string, number>;
}

export interface ModelInfoResponse {
  model_version: string;
  variant: string;
  model_type: string;
  feature_count: number;
  features: string[];
  scaled_features: string[];
  supported_transaction_types: TransactionType[];
  calibration_method: string;
  risk_threshold: number;
  raw_threshold_reference?: number | null;
  model_size_mb?: number | null;
  shap_enabled: boolean;
  excluded_features_note: string;
  research_disclaimer: string;
  metrics_summary: {
    val_thresh_platt?: {
      pr_auc?: number;
      roc_auc?: number;
      brier_score?: number;
      ece_10bin?: number;
    } | null;
    dev_bench_400_743_cal_f1_opt?: {
      threshold?: number;
      precision?: number;
      recall?: number;
      f1?: number;
      pr_auc?: number;
      roc_auc?: number;
      brier_score?: number;
      ece_10bin?: number;
      tn?: number;
      fp?: number;
      fn?: number;
      tp?: number;
      fpr?: number;
      fnr?: number;
    } | null;
    single_tx_latency_ms?: {
      p50_ms?: number;
      p95_ms?: number;
      p99_ms?: number;
    } | null;
    benchmark_caveat?: string | null;
  };
}

export interface SessionPredictionRecord {
  id: string;
  timestamp: string;
  request: TransactionRequest;
  response: PredictionResponse;
  source: "LIVE_API";
}

export interface DemoBatchSample {
  label: string;
  description: string;
  transaction: TransactionRequest;
}

export type UserRole = "ADMIN" | "FRAUD_ANALYST";

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  full_name: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
}
