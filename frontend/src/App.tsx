import { BrowserRouter, Route, Routes } from "react-router-dom";
import { PaySentinelProvider } from "@/hooks/usePaySentinel";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { OverviewPage } from "@/pages/OverviewPage";
import { MonitoringPage } from "@/pages/MonitoringPage";
import { FraudDetectionPage } from "@/pages/FraudDetectionPage";
import { ExplainabilityPage } from "@/pages/ExplainabilityPage";
import { BatchAnalysisPage } from "@/pages/BatchAnalysisPage";
import { ModelInsightsPage } from "@/pages/ModelInsightsPage";
import { SettingsPage } from "@/pages/SettingsPage";

export default function App() {
  return (
    <PaySentinelProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<DashboardLayout />}>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/monitoring" element={<MonitoringPage />} />
            <Route path="/detect" element={<FraudDetectionPage />} />
            <Route path="/explainability" element={<ExplainabilityPage />} />
            <Route path="/batch" element={<BatchAnalysisPage />} />
            <Route path="/model" element={<ModelInsightsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </PaySentinelProvider>
  );
}
