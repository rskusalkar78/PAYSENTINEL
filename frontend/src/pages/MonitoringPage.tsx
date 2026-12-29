import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Database, RefreshCw } from "lucide-react";
import { extractApiError, paysentinelApi } from "@/services/api";
import type { FraudAlertRecord, TransactionRecord } from "@/types/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatScore } from "@/utils/format";

export function MonitoringPage() {
  const [transactions, setTransactions] = useState<TransactionRecord[]>([]);
  const [alerts, setAlerts] = useState<FraudAlertRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [txTypeFilter, setTxTypeFilter] = useState<string>("");
  const [classFilter, setClassFilter] = useState<string>("");
  const [isLoading, setIsLoading] = useState(false);
  const [dbError, setDbError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setDbError(null);
    try {
      const [txRes, alertRes] = await Promise.all([
        paysentinelApi.getTransactions({
          page,
          page_size: 15,
          transaction_type: txTypeFilter || undefined,
          classification: classFilter || undefined,
        }),
        paysentinelApi.getAlerts({ page: 1, page_size: 10 }),
      ]);
      setTransactions(txRes.items);
      setTotal(txRes.total);
      setTotalPages(txRes.total_pages);
      setAlerts(alertRes.items);
    } catch (err) {
      setDbError(extractApiError(err));
      setTransactions([]);
      setAlerts([]);
    } finally {
      setIsLoading(false);
    }
  }, [page, txTypeFilter, classFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Transaction Monitoring
          </h1>
          <p className="mt-1 text-sm text-[#9ca3af]">
            Persistent PostgreSQL transaction history and fraud alerts (`GET /api/v1/transactions`, `/alerts`).
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={isLoading}>
          <RefreshCw className={`h-4 w-4 ${isLoading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {dbError && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          <div>
            <p className="font-medium">Database unavailable</p>
            <p className="mt-1 text-xs text-amber-200/80">{dbError}</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Database className="h-4 w-4 text-[#60a5fa]" />
                Persisted Transactions ({total})
              </CardTitle>
              <CardDescription>Real PostgreSQL records only (no demo fixtures).</CardDescription>
            </div>
            <div className="flex flex-wrap gap-2">
              <select
                value={txTypeFilter}
                onChange={(e) => {
                  setTxTypeFilter(e.target.value);
                  setPage(1);
                }}
                className="h-8 rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-2.5 text-xs text-white"
              >
                <option value="">All Types</option>
                <option value="TRANSFER">TRANSFER</option>
                <option value="CASH_OUT">CASH_OUT</option>
                <option value="PAYMENT">PAYMENT</option>
                <option value="CASH_IN">CASH_IN</option>
                <option value="DEBIT">DEBIT</option>
              </select>
              <select
                value={classFilter}
                onChange={(e) => {
                  setClassFilter(e.target.value);
                  setPage(1);
                }}
                className="h-8 rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-2.5 text-xs text-white"
              >
                <option value="">All Risks</option>
                <option value="HIGH_RISK">HIGH_RISK</option>
                <option value="LOW_RISK">LOW_RISK</option>
              </select>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {isLoading ? (
              <div className="py-12 text-center text-xs text-[#9ca3af]">
                Loading persisted transactions...
              </div>
            ) : transactions.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[#2d3a54] py-12 text-center text-xs text-[#6b7280]">
                No database records found matching the selected filters.
              </div>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#1f2937] text-[#6b7280]">
                        <th className="pb-2.5 font-medium">ID</th>
                        <th className="pb-2.5 font-medium">Type</th>
                        <th className="pb-2.5 font-medium">Amount</th>
                        <th className="pb-2.5 font-medium">Hour</th>
                        <th className="pb-2.5 font-medium">Cal. Score</th>
                        <th className="pb-2.5 font-medium">Classification</th>
                        <th className="pb-2.5 font-medium">Created</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1f2937]">
                      {transactions.map((tx) => (
                        <tr key={tx.id} className="hover:bg-[#161f33]/40">
                          <td className="font-mono-num py-2.5 text-[#d1d5db]">#{tx.id}</td>
                          <td className="py-2.5 font-medium text-white">{tx.transaction_type}</td>
                          <td className="font-mono-num py-2.5 text-[#e5e7eb]">
                            {formatCurrency(tx.amount)}
                          </td>
                          <td className="font-mono-num py-2.5 text-[#9ca3af]">
                            {tx.transaction_hour}:00
                          </td>
                          <td className="font-mono-num py-2.5 font-medium text-white">
                            {formatScore(tx.calibrated_risk_score, 4)}
                          </td>
                          <td className="py-2.5">
                            <Badge variant={tx.prediction_classification === "HIGH_RISK" ? "danger" : "safe"}>
                              {tx.prediction_classification}
                            </Badge>
                          </td>
                          <td className="font-mono-num py-2.5 text-[#6b7280]">
                            {new Date(tx.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="flex items-center justify-between pt-2 text-xs text-[#9ca3af]">
                  <span>
                    Page {page} of {Math.max(1, totalPages)}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => p - 1)}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Fraud Alerts ({alerts.length})</CardTitle>
            <CardDescription>Auto-created for HIGH_RISK scores</CardDescription>
          </CardHeader>
          <CardContent>
            {alerts.length === 0 ? (
              <p className="py-12 text-center text-xs text-[#6b7280]">
                No fraud alerts recorded.
              </p>
            ) : (
              <div className="space-y-2.5">
                {alerts.map((al) => (
                  <div
                    key={al.alert_id}
                    className="flex items-center justify-between rounded-lg border border-red-500/20 bg-red-500/5 px-3 py-2.5"
                  >
                    <div>
                      <p className="text-xs font-medium text-white">
                        Alert #{al.alert_id} · Tx #{al.transaction_id}
                      </p>
                      <p className="font-mono-num text-[11px] text-[#9ca3af]">
                        {new Date(al.created_at).toLocaleString()}
                      </p>
                    </div>
                    <Badge variant="danger">{formatScore(al.risk_score, 3)}</Badge>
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
