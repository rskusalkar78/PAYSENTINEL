import type { LucideIcon } from "lucide-react";
import { motion } from "framer-motion";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/utils/format";

interface StatCardProps {
  title: string;
  value: string;
  subtitle?: string;
  icon: LucideIcon;
  tone?: "default" | "safe" | "danger" | "info" | "warning";
}

const TONE_MAP = {
  default: "bg-[#161f33] text-[#9ca3af]",
  safe: "bg-emerald-500/10 text-emerald-400",
  danger: "bg-red-500/10 text-red-400",
  info: "bg-blue-500/10 text-blue-400",
  warning: "bg-amber-500/10 text-amber-400",
};

export function StatCard({
  title,
  value,
  subtitle,
  icon: Icon,
  tone = "default",
}: StatCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
    >
      <Card className="h-full border-[#1f2937] bg-[#111827] hover:border-[#2d3a54] transition-colors">
        <CardContent className="p-5">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-medium text-[#9ca3af]">{title}</p>
              <p className="font-mono-num mt-2 text-2xl font-semibold tracking-tight text-white">
                {value}
              </p>
              {subtitle && (
                <p className="mt-1.5 text-xs text-[#6b7280]">{subtitle}</p>
              )}
            </div>
            <div
              className={cn(
                "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
                TONE_MAP[tone]
              )}
            >
              <Icon className="h-4 w-4" />
            </div>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
