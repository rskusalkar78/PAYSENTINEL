import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BrainCircuit,
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  Menu,
  RefreshCw,
  Settings,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/utils/format";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/monitoring", label: "Transaction Monitoring", icon: Activity },
  { to: "/detect", label: "Fraud Detection", icon: ShieldAlert },
  { to: "/explainability", label: "Explainable AI", icon: BrainCircuit },
  { to: "/batch", label: "Batch Analysis", icon: FileSpreadsheet },
  { to: "/model", label: "Model Insights", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { user, logout } = useAuth();
  const { backendOnline, isCheckingBackend, refreshBackendStatus, modelInfo } =
    usePaySentinel();

  return (
    <div className="flex min-h-screen bg-[#0b0f19] text-[#f3f4f6]">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[#1f2937] bg-[#0e1424] transition-transform duration-200 lg:static lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-[#1f2937] px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#3b82f6]/15 text-[#3b82f6]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-tight text-white">
                PaySentinel
              </p>
              <p className="text-[10px] font-medium uppercase tracking-wider text-[#6b7280]">
                Fraud Risk Console
              </p>
            </div>
          </div>
          <button
            className="text-[#9ca3af] hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-[#3b82f6]/15 text-[#60a5fa]"
                      : "text-[#9ca3af] hover:bg-[#161f33] hover:text-[#f3f4f6]"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-[#1f2937] p-4">
          <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3">
            <p className="text-[11px] font-medium text-amber-300">
              Research Prototype
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-[#9ca3af]">
              Synthetic PaySim model. Scores are risk indicators, not guaranteed
              fraud probabilities.
            </p>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-[#1f2937] bg-[#0b0f19]/90 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg p-1.5 text-[#9ca3af] hover:bg-[#161f33] hover:text-white lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open sidebar"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:block">
              <p className="text-xs text-[#6b7280]">Active Model</p>
              <p className="font-mono-num text-xs font-medium text-[#e5e7eb]">
                {modelInfo?.model_version || "Unavailable (connect backend)"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {user && (
              <div className="hidden items-center gap-2 sm:flex">
                <span className="text-xs text-[#9ca3af]">{user.email}</span>
                <Badge variant={user.role === "ADMIN" ? "info" : "default"}>
                  {user.role}
                </Badge>
              </div>
            )}
            <Badge variant={backendOnline ? "safe" : "danger"}>
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  backendOnline ? "bg-emerald-400" : "bg-red-400"
                )}
              />
              {isCheckingBackend
                ? "Checking API..."
                : backendOnline
                ? "FastAPI Online"
                : "FastAPI Offline"}
            </Badge>
            <button
              onClick={() => void refreshBackendStatus()}
              disabled={isCheckingBackend}
              className="rounded-lg border border-[#1f2937] bg-[#111827] p-2 text-[#9ca3af] transition-colors hover:border-[#2d3a54] hover:text-white disabled:opacity-50 cursor-pointer"
              title="Refresh backend status"
              aria-label="Refresh backend status"
            >
              <RefreshCw
                className={cn("h-4 w-4", isCheckingBackend && "animate-spin")}
              />
            </button>
            <button
              onClick={() => void logout()}
              className="rounded-lg border border-[#1f2937] bg-[#111827] p-2 text-[#9ca3af] transition-colors hover:border-red-500/40 hover:text-red-400 cursor-pointer"
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
