import { useState } from "react";
import { AlertCircle, CheckCircle2, ShieldAlert } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { extractApiError, paysentinelApi } from "@/services/api";
import type { PredictionResponse, TransactionRequest } from "@/types/api";
import { TransactionForm } from "@/components/transactions/TransactionForm";
import { ShapChart } from "@/components/charts/ShapChart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatScore } from "@/utils/format";

export function FraudDetectionPage() {
  const { recordPrediction } = usePaySentinel();
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PredictionResponse | null>(null);

  const handlePredict = async (
    payload: TransactionRequest,
    includeExplanation: boolean
  ) => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await paysentinelApi.predict(payload, includeExplanation);
      setResult(response);
      recordPrediction(payload, response);
    } catch (err) {
      setError(extractApiError(err));
      setResult(null);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Real-Time Fraud Detection
        </h1>
        <p className="mt-1 text-sm text-[#9ca3af]">
          Submit a transaction matching the exact 10-feature cyclical_time FastAPI schema (`POST /api/v1/predict`).
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Transaction Input</CardTitle>
            <CardDescription>
              Excludes `oldbalanceDest` and post-transaction balances.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TransactionForm onSubmit={handlePredict} isLoading={isLoading} />
          </CardContent>
        </Card>

        <div className="space-y-6 lg:col-span-7">
          {error && (
            <div className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
              <div>
                <p className="font-medium">Prediction Request Failed</p>
                <p className="mt-1 text-xs text-red-200/80">{error}</p>
              </div>
            </div>
          )}

          {!result && !error && (
            <Card>
              <CardContent className="flex h-64 flex-col items-center justify-center text-center">
                <ShieldAlert className="h-9 w-9 text-[#4b5563]" />
                <p className="mt-3 text-sm font-medium text-[#d1d5db]">
                  Ready to evaluate a transaction
                </p>
                <p className="mt-1 max-w-sm text-xs text-[#6b7280]">
                  Enter transaction details on the left or load a demo input sample to retrieve live XGBoost + Platt scores.
                </p>
              </CardContent>
            </Card>
          )}

          {result && (
            <>
              <Card>
                <CardHeader className="flex flex-row items-center justify-between space-y-0">
                  <div>
                    <CardTitle>Prediction Result (Live API)</CardTitle>
                    <CardDescription>
                      Model: {result.model_version} · Calibration: {result.calibration_method}
                    </CardDescription>
                  </div>
                  <Badge variant={result.is_flagged ? "danger" : "safe"}>
                    {result.is_flagged ? (
                      <ShieldAlert className="h-3.5 w-3.5" />
                    ) : (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    )}
                    {result.risk_classification}
                  </Badge>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="rounded-lg border border-[#1f2937] bg-[#0b0f19] p-3.5">
                      <p className="text-[11px] text-[#9ca3af]">Calibrated Risk Score</p>
                      <p className="font-mono-num mt-1 text-2xl font-semibold text-white">
                        {formatScore(result.calibrated_risk_score, 4)}
                      </p>
                    </div>
                    <div className="rounded-lg border border-[#1f2937] bg-[#0b0f19] p-3.5">
                      <p className="text-[11px] text-[#9ca3af]">Raw XGBoost Score</p>
                      <p className="font-mono-num mt-1 text-2xl font-semibold text-[#d1d5db]">
                        {formatScore(result.raw_score, 4)}
                      </p>
                    </div>
                    <div className="rounded-lg border border-[#1f2937] bg-[#0b0f19] p-3.5">
                      <p className="text-[11px] text-[#9ca3af]">Threshold Used</p>
                      <p className="font-mono-num mt-1 text-2xl font-semibold text-amber-300">
                        {formatScore(result.threshold_used, 4)}
                      </p>
                    </div>
                  </div>
                  <p className="text-[11px] leading-relaxed text-[#6b7280]">
                    {result.disclaimer}
                  </p>
                </CardContent>
              </Card>

              {result.explanation && (
                <Card>
                  <CardHeader>
                    <CardTitle>Local SHAP Attribution (isFraud = 1 log-odds)</CardTitle>
                    <CardDescription>
                      Base margin: {formatScore(result.explanation.base_value_log_odds, 4)} → Final margin: {formatScore(result.explanation.final_margin_log_odds, 4)}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <ShapChart contributions={result.explanation.contributions} />
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
