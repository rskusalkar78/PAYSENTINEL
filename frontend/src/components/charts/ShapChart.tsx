import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { FeatureContribution } from "@/types/api";

interface ShapChartProps {
  contributions: FeatureContribution[];
}

export function ShapChart({ contributions }: ShapChartProps) {
  const data = contributions.map((c) => ({
    feature: c.feature,
    shap_value: Number(c.shap_value.toFixed(4)),
    feature_value: c.feature_value,
  }));

  return (
    <div className="h-80 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 8, right: 24, left: 20, bottom: 8 }}
        >
          <XAxis
            type="number"
            stroke="#6b7280"
            fontSize={11}
            tickLine={false}
            axisLine={{ stroke: "#1f2937" }}
          />
          <YAxis
            type="category"
            dataKey="feature"
            width={155}
            stroke="#9ca3af"
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <ReferenceLine x={0} stroke="#374151" strokeWidth={1.5} />
          <Tooltip
            cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
            contentStyle={{
              backgroundColor: "#0e1424",
              borderColor: "#2d3a54",
              borderRadius: "8px",
              fontSize: "12px",
              color: "#f3f4f6",
            }}
            formatter={(val: number, _name, item) => [
              `${val >= 0 ? "+" : ""}${val.toFixed(4)} log-odds (value: ${item.payload.feature_value})`,
              "SHAP Attribution",
            ]}
          />
          <Bar dataKey="shap_value" radius={[0, 4, 4, 0]}>
            {data.map((entry, idx) => (
              <Cell
                key={`shap-${idx}`}
                fill={entry.shap_value >= 0 ? "#ef4444" : "#10b981"}
                fillOpacity={0.85}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
