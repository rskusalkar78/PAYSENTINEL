import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SessionPredictionRecord } from "@/types/api";

interface RiskDistributionChartProps {
  history: SessionPredictionRecord[];
}

export function RiskDistributionChart({ history }: RiskDistributionChartProps) {
  const buckets = [
    { range: "0.0–0.2", count: 0 },
    { range: "0.2–0.4", count: 0 },
    { range: "0.4–0.6", count: 0 },
    { range: "0.6–0.8", count: 0 },
    { range: "0.8–1.0", count: 0 },
  ];

  for (const item of history) {
    const s = item.response.calibrated_risk_score;
    const idx = Math.min(4, Math.max(0, Math.floor(s * 5)));
    buckets[idx].count += 1;
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={buckets} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
          <XAxis
            dataKey="range"
            stroke="#9ca3af"
            fontSize={11}
            tickLine={false}
            axisLine={{ stroke: "#1f2937" }}
          />
          <YAxis
            allowDecimals={false}
            stroke="#6b7280"
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
            contentStyle={{
              backgroundColor: "#0e1424",
              borderColor: "#2d3a54",
              borderRadius: "8px",
              fontSize: "12px",
              color: "#f3f4f6",
            }}
          />
          <Bar dataKey="count" name="Transactions" fill="#3b82f6" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
