import { Link } from "react-router-dom";
import { BrainCircuit } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { ShapChart } from "@/components/charts/ShapChart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatScore } from "@/utils/format";

export function ExplainabilityPage() {
  const { latestExplained } = usePaySentinel();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Explainable AI (SHAP)
        </h1>
        <p className="mt-1 text-sm text-[#9ca3af]">
          Inspect real TreeExplainer log-odds attributions returned by the FastAPI backend.
        </p>
      </div>

      {!latestExplained || !latestExplained.response.explanation ? (
        <Card>
          <CardContent className="flex h-72 flex-col items-center justify-center text-center">
            <BrainCircuit className="h-10 w-10 text-[#4b5563]" />
            <p className="mt-3 text-sm font-medium text-[#d1d5db]">
              No SHAP explanation captured yet
            </p>
            <p className="mt-1 max-w-md text-xs text-[#6b7280]">
              Submit a transaction on the Fraud Detection page with SHAP attribution enabled to inspect exact feature contributions here.
            </p>
            <Link to="/detect" className="mt-4">
              <Button size="sm">Score & Explain Transaction</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0">
              <div>
                <CardTitle>
                  Latest Explained Transaction ({latestExplained.id})
                </CardTitle>
                <CardDescription>
                  {latestExplained.request.transaction_type} ·{" "}
                  {formatCurrency(latestExplained.request.amount)} · Calibrated score:{" "}
                  {formatScore(latestExplained.response.calibrated_risk_score, 4)}
                </CardDescription>
              </div>
              <Badge variant={latestExplained.response.is_flagged ? "danger" : "safe"}>
                {latestExplained.response.risk_classification}
              </Badge>
            </CardHeader>
            <CardContent>
              <ShapChart
                contributions={latestExplained.response.explanation.contributions}
              />
              <p className="mt-3 text-xs text-[#6b7280]">
                {latestExplained.response.explanation.note}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Exact Feature Contribution Table</CardTitle>
              <CardDescription>
                Red increases predicted fraud log-odds; green decreases it.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1f2937] text-[#6b7280]">
                      <th className="pb-2.5 font-medium">Feature</th>
                      <th className="pb-2.5 font-medium">Unscaled Input Value</th>
                      <th className="pb-2.5 font-medium">SHAP Value (log-odds)</th>
                      <th className="pb-2.5 font-medium">Direction</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1f2937]">
                    {latestExplained.response.explanation.contributions.map((c) => (
                      <tr key={c.feature}>
                        <td className="font-mono-num py-2.5 text-white">{c.feature}</td>
                        <td className="font-mono-num py-2.5 text-[#9ca3af]">
                          {c.feature_value.toFixed(4)}
                        </td>
                        <td className="font-mono-num py-2.5 font-medium text-white">
                          {c.shap_value >= 0 ? "+" : ""}
                          {c.shap_value.toFixed(5)}
                        </td>
                        <td className="py-2.5">
                          <Badge variant={c.shap_value >= 0 ? "danger" : "safe"}>
                            {c.shap_value >= 0 ? "Increases Risk" : "Decreases Risk"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
