import { useState } from "react";
import { Trash2 } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatScore } from "@/utils/format";

export function MonitoringPage() {
  const { history, clearHistory } = usePaySentinel();
  const [filter, setFilter] = useState<"ALL" | "HIGH_RISK" | "LOW_RISK">("ALL");

  const filtered = history.filter((item) =>
    filter === "ALL" ? true : item.response.risk_classification === filter
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Transaction Monitoring
          </h1>
          <p className="mt-1 text-sm text-[#9ca3af]">
            Audit log of live API predictions executed in this session (no database persistence yet).
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(["ALL", "HIGH_RISK", "LOW_RISK"] as const).map((f) => (
            <Button
              key={f}
              size="sm"
              variant={filter === f ? "default" : "secondary"}
              onClick={() => setFilter(f)}
            >
              {f === "ALL" ? "All" : f === "HIGH_RISK" ? "High Risk" : "Low Risk"}
            </Button>
          ))}
          {history.length > 0 && (
            <Button size="sm" variant="ghost" onClick={clearHistory} title="Clear session log">
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Scored Transactions ({filtered.length})</CardTitle>
          <CardDescription>
            Every row reflects an actual response returned by the FastAPI prediction endpoints.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {filtered.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#2d3a54] py-14 text-center text-sm text-[#6b7280]">
              No matching live transactions in this session yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-xs">
                <thead>
                  <tr className="border-b border-[#1f2937] text-[#6b7280]">
                    <th className="pb-3 font-medium">ID</th>
                    <th className="pb-3 font-medium">Type</th>
                    <th className="pb-3 font-medium">Amount</th>
                    <th className="pb-3 font-medium">Origin Balance</th>
                    <th className="pb-3 font-medium">Hour</th>
                    <th className="pb-3 font-medium">Raw Score</th>
                    <th className="pb-3 font-medium">Calibrated Score</th>
                    <th className="pb-3 font-medium">Classification</th>
                    <th className="pb-3 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1f2937]">
                  {filtered.map((item) => (
                    <tr key={item.id} className="hover:bg-[#161f33]/40">
                      <td className="font-mono-num py-3 text-[#d1d5db]">{item.id}</td>
                      <td className="py-3 font-medium text-white">
                        {item.request.transaction_type}
                      </td>
                      <td className="font-mono-num py-3 text-[#e5e7eb]">
                        {formatCurrency(item.request.amount)}
                      </td>
                      <td className="font-mono-num py-3 text-[#9ca3af]">
                        {formatCurrency(item.request.oldbalance_org)}
                      </td>
                      <td className="font-mono-num py-3 text-[#9ca3af]">
                        {item.request.hour ?? `${(item.request.step ?? 0) % 24} (step)`}
                      </td>
                      <td className="font-mono-num py-3 text-[#9ca3af]">
                        {formatScore(item.response.raw_score, 4)}
                      </td>
                      <td className="font-mono-num py-3 font-medium text-white">
                        {formatScore(item.response.calibrated_risk_score, 4)}
                      </td>
                      <td className="py-3">
                        <Badge variant={item.response.is_flagged ? "danger" : "safe"}>
                          {item.response.risk_classification}
                        </Badge>
                      </td>
                      <td className="py-3">
                        <Badge variant="info">{item.source}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
