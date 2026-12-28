import { useState } from "react";
import { AlertCircle, Loader2, Play } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { extractApiError, paysentinelApi } from "@/services/api";
import type { BatchPredictionResponse, TransactionRequest } from "@/types/api";
import { DEMO_INPUT_SAMPLES } from "@/utils/demoSamples";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatScore } from "@/utils/format";

const DEFAULT_JSON = JSON.stringify(
  DEMO_INPUT_SAMPLES.map((s) => s.transaction),
  null,
  2
);

export function BatchAnalysisPage() {
  const { recordPrediction } = usePaySentinel();
  const [jsonInput, setJsonInput] = useState<string>(DEFAULT_JSON);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [batchResult, setBatchResult] = useState<BatchPredictionResponse | null>(null);
  const [submittedTxs, setSubmittedTxs] = useState<TransactionRequest[]>([]);

  const handleRunBatch = async () => {
    setError(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(jsonInput);
    } catch {
      setError("Invalid JSON syntax. Provide an array of transaction objects.");
      return;
    }

    if (!Array.isArray(parsed) || parsed.length === 0) {
      setError("Payload must be a non-empty JSON array of TransactionRequest objects.");
      return;
    }

    const txs = parsed as TransactionRequest[];
    setIsLoading(true);
    try {
      const response = await paysentinelApi.predictBatch({ transactions: txs });
      setBatchResult(response);
      setSubmittedTxs(txs);
      txs.forEach((tx, idx) => {
        if (response.predictions[idx]) {
          recordPrediction(tx, response.predictions[idx]);
        }
      });
    } catch (err) {
      setError(extractApiError(err));
      setBatchResult(null);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Batch Analysis
        </h1>
        <p className="mt-1 text-sm text-[#9ca3af]">
          Score multiple transactions in one vectorized request (`POST /api/v1/predict/batch`). Prefilled JSON contains demo INPUTS only.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Batch Transaction Payload (JSON Array)</CardTitle>
          <CardDescription>
            Each object requires `transaction_type`, `amount`, `oldbalance_org`, and `hour` (0–23) or `step` (≥ 1).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <textarea
            value={jsonInput}
            onChange={(e) => setJsonInput(e.target.value)}
            rows={10}
            className="font-mono-num w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] p-3 text-xs text-[#e5e7eb] focus:border-[#3b82f6] focus:outline-none"
          />
          {error && (
            <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}
          <div className="flex items-center gap-3">
            <Button onClick={() => void handleRunBatch()} disabled={isLoading}>
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Scoring Batch...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Submit Batch to API
                </>
              )}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setJsonInput(DEFAULT_JSON)}
            >
              Reset Demo Inputs
            </Button>
          </div>
        </CardContent>
      </Card>

      {batchResult && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Batch Scoring Results (Live API)</CardTitle>
              <CardDescription>
                {batchResult.count} scored · {batchResult.flagged_count} flagged · Threshold: {formatScore(batchResult.threshold_used, 4)}
              </CardDescription>
            </div>
            <Badge variant={batchResult.flagged_count > 0 ? "danger" : "safe"}>
              {batchResult.flagged_count} HIGH_RISK
            </Badge>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[600px] text-left text-xs">
                <thead>
                  <tr className="border-b border-[#1f2937] text-[#6b7280]">
                    <th className="pb-2.5 font-medium">#</th>
                    <th className="pb-2.5 font-medium">Type</th>
                    <th className="pb-2.5 font-medium">Amount</th>
                    <th className="pb-2.5 font-medium">Raw Score</th>
                    <th className="pb-2.5 font-medium">Calibrated Score</th>
                    <th className="pb-2.5 font-medium">Classification</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1f2937]">
                  {batchResult.predictions.map((pred, idx) => (
                    <tr key={idx}>
                      <td className="font-mono-num py-2.5 text-[#6b7280]">{idx + 1}</td>
                      <td className="py-2.5 font-medium text-white">
                        {submittedTxs[idx]?.transaction_type ?? "—"}
                      </td>
                      <td className="font-mono-num py-2.5 text-[#d1d5db]">
                        {submittedTxs[idx]?.amount?.toLocaleString() ?? "—"}
                      </td>
                      <td className="font-mono-num py-2.5 text-[#9ca3af]">
                        {formatScore(pred.raw_score, 4)}
                      </td>
                      <td className="font-mono-num py-2.5 font-medium text-white">
                        {formatScore(pred.calibrated_risk_score, 4)}
                      </td>
                      <td className="py-2.5">
                        <Badge variant={pred.is_flagged ? "danger" : "safe"}>
                          {pred.risk_classification}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
