import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  Gauge,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { paysentinelApi } from "@/services/api";
import type { DashboardStatsResponse } from "@/types/api";
import { StatCard } from "@/components/dashboard/StatCard";
import { RiskDistributionChart } from "@/components/charts/RiskDistributionChart";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatScore } from "@/utils/format";

export function OverviewPage() {
  const { history, modelInfo, health, backendOnline, backendError } = usePaySentinel();
  const [dbStats, setDbStats] = useState<DashboardStatsResponse | null>(null);

  useEffect(() => {
    if (!health?.database_connected) {
      setDbStats(null);
      return;
    }
    void paysentinelApi
      .getDashboardStats()
      .then(setDbStats)
      .catch(() => setDbStats(null));
  }, [health?.database_connected, history.length]);

  const totalScored = dbStats ? dbStats.total_transactions : history.length;
  const flaggedCount = dbStats
    ? dbStats.high_risk_count
    : history.filter((h) => h.response.is_flagged).length;
  const statsSourceLabel = dbStats ? "PostgreSQL database" : "Session fallback (DB offline)";
  const devMetrics = modelInfo?.metrics_summary?.dev_bench_400_743_cal_f1_opt;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Dashboard Overview
          </h1>
          <p className="mt-1 text-sm text-[#9ca3af]">
            Real-time pre-transaction fraud scoring connected to your local FastAPI backend.
          </p>
        </div>
        <Link to="/detect">
          <Button>
            Run Fraud Detection
            <ArrowRight className="h-4 w-4" />
          </Button>
        </Link>
      </div>

      {!backendOnline && (
        <div className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
          <div>
            <p className="font-medium">Backend connection unavailable</p>
            <p className="mt-1 text-xs text-red-200/80">
              {backendError || "Start FastAPI on http://127.0.0.1:8000 to enable live inference."}
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Transactions Scored"
          value={String(totalScored)}
          subtitle={statsSourceLabel}
          icon={Activity}
          tone="info"
        />
        <StatCard
          title="High-Risk Flags"
          value={String(flaggedCount)}
          subtitle={
            dbStats
              ? `${dbStats.flagged_rate_pct.toFixed(1)}% rate · ${dbStats.open_alerts} open alerts`
              : totalScored > 0
              ? `${((flaggedCount / totalScored) * 100).toFixed(1)}% flagged (session)`
              : "Submit transactions to populate"
          }
          icon={ShieldAlert}
          tone={flaggedCount > 0 ? "danger" : "safe"}
        />
        <StatCard
          title="Active Decision Threshold"
          value={modelInfo ? formatScore(modelInfo.risk_threshold, 4) : "—"}
          subtitle="Platt-calibrated (val F1-optimal)"
          icon={Gauge}
          tone="warning"
        />
        <StatCard
          title="Dev Benchmark PR-AUC"
          value={devMetrics?.pr_auc != null ? formatScore(devMetrics.pr_auc, 4) : "—"}
          subtitle={
            devMetrics?.f1 != null
              ? `F1: ${devMetrics.f1.toFixed(4)} (steps 400–743)`
              : "Load /api/v1/model/info"
          }
          icon={Cpu}
          tone="default"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Session Risk Score Distribution</CardTitle>
            <CardDescription>
              Histogram of Platt-calibrated scores returned by POST /api/v1/predict in this session.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {totalScored === 0 ? (
              <div className="flex h-64 flex-col items-center justify-center rounded-lg border border-dashed border-[#2d3a54] bg-[#0b0f19]/50 px-4 text-center">
                <ShieldCheck className="h-8 w-8 text-[#4b5563]" />
                <p className="mt-3 text-sm font-medium text-[#d1d5db]">
                  No live predictions yet
                </p>
                <p className="mt-1 max-w-sm text-xs text-[#6b7280]">
                  PaySentinel never fabricates historical records. Score a single transaction or run a batch to inspect real API distributions.
                </p>
                <Link to="/batch" className="mt-4">
                  <Button variant="secondary" size="sm">
                    Go to Batch Analysis
                  </Button>
                </Link>
              </div>
            ) : (
              <RiskDistributionChart history={history} />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Live Predictions</CardTitle>
            <CardDescription>Latest scores from this browser session</CardDescription>
          </CardHeader>
          <CardContent>
            {history.length === 0 ? (
              <p className="py-12 text-center text-xs text-[#6b7280]">
                Waiting for first prediction...
              </p>
            ) : (
              <div className="space-y-2.5">
                {history.slice(0, 6).map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between rounded-lg border border-[#1f2937] bg-[#0b0f19]/60 px-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-white">
                        {item.request.transaction_type} · {formatCurrency(item.request.amount)}
                      </p>
                      <p className="font-mono-num text-[11px] text-[#6b7280]">
                        {item.id}
                      </p>
                    </div>
                    <Badge variant={item.response.is_flagged ? "danger" : "safe"}>
                      {formatScore(item.response.calibrated_risk_score, 3)}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
