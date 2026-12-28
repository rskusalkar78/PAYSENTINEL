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
}

export interface BatchPredictionRequest {
  transactions: TransactionRequest[];
}

export interface BatchPredictionResponse {
  count: number;
  flagged_count: number;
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
  model_version: string;
  environment: string;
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
