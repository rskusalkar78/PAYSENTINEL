import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "@/hooks/useAuth";
import { PaySentinelProvider } from "@/hooks/usePaySentinel";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { MonitoringPage } from "@/pages/MonitoringPage";
import { FraudDetectionPage } from "@/pages/FraudDetectionPage";
import { ExplainabilityPage } from "@/pages/ExplainabilityPage";
import { BatchAnalysisPage } from "@/pages/BatchAnalysisPage";
import { ModelInsightsPage } from "@/pages/ModelInsightsPage";
import { SettingsPage } from "@/pages/SettingsPage";

export default function App() {
  return (
    <AuthProvider>
      <PaySentinelProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route
              element={
                <ProtectedRoute>
                  <DashboardLayout />
                </ProtectedRoute>
              }
            >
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
    </AuthProvider>
  );
}
