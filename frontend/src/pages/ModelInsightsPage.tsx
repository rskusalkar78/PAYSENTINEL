import { AlertTriangle, Cpu } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatScore } from "@/utils/format";

export function ModelInsightsPage() {
  const { modelInfo, backendOnline, backendError } = usePaySentinel();

  if (!backendOnline || !modelInfo) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-white">Model Insights</h1>
        <div className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
          <div>
            <p className="font-medium">Could not fetch `/api/v1/model/info`</p>
            <p className="mt-1 text-xs text-red-200/80">{backendError}</p>
          </div>
        </div>
      </div>
    );
  }

  const dev = modelInfo.metrics_summary?.dev_bench_400_743_cal_f1_opt;
  const lat = modelInfo.metrics_summary?.single_tx_latency_ms;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Model Insights
        </h1>
        <p className="mt-1 text-sm text-[#9ca3af]">
          Live metadata fetched directly from `GET /api/v1/model/info`.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs text-[#9ca3af]">Variant</p>
            <p className="font-mono-num mt-1.5 text-lg font-semibold text-white">
              {modelInfo.variant}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs text-[#9ca3af]">Feature Count</p>
            <p className="font-mono-num mt-1.5 text-lg font-semibold text-white">
              {modelInfo.feature_count}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs text-[#9ca3af]">Dev Bench F1 (Calibrated)</p>
            <p className="font-mono-num mt-1.5 text-lg font-semibold text-emerald-400">
              {dev?.f1 != null ? formatScore(dev.f1, 4) : "—"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs text-[#9ca3af]">Local CPU Latency (p50)</p>
            <p className="font-mono-num mt-1.5 text-lg font-semibold text-blue-400">
              {lat?.p50_ms != null ? `${lat.p50_ms} ms` : "—"}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-[#60a5fa]" />
            <CardTitle>Exact Feature Contract (Ordered)</CardTitle>
          </div>
          <CardDescription>{modelInfo.excluded_features_note}</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {modelInfo.features.map((feat, idx) => {
              const isScaled = modelInfo.scaled_features.includes(feat);
              return (
                <Badge key={feat} variant={isScaled ? "info" : "default"}>
                  <span className="font-mono-num text-[#6b7280]">{idx + 1}.</span>
                  <span className="font-mono-num">{feat}</span>
                  {isScaled && <span className="text-[10px] opacity-75">(scaled)</span>}
                </Badge>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {dev && (
        <Card>
          <CardHeader>
            <CardTitle>Development Benchmark Metrics (Steps 400–743)</CardTitle>
            <CardDescription>
              {modelInfo.metrics_summary?.benchmark_caveat}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ["PR-AUC", dev.pr_auc],
                ["ROC-AUC", dev.roc_auc],
                ["Precision", dev.precision],
                ["Recall", dev.recall],
                ["Brier", dev.brier_score],
                ["ECE (10-bin)", dev.ece_10bin],
              ].map(([label, val]) => (
                <div key={String(label)} className="rounded-lg border border-[#1f2937] bg-[#0b0f19] p-3">
                  <p className="text-[11px] text-[#9ca3af]">{label}</p>
                  <p className="font-mono-num mt-1 text-base font-semibold text-white">
                    {typeof val === "number" ? val.toFixed(4) : "—"}
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
