import { useState } from "react";
import { CheckCircle2, RefreshCw } from "lucide-react";
import { usePaySentinel } from "@/hooks/usePaySentinel";
import { DEFAULT_API_BASE_URL } from "@/services/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function SettingsPage() {
  const { apiBaseUrl, updateApiBaseUrl, refreshBackendStatus, backendOnline } =
    usePaySentinel();
  const [inputUrl, setInputUrl] = useState(apiBaseUrl);
  const [saved, setSaved] = useState(false);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updateApiBaseUrl(inputUrl || DEFAULT_API_BASE_URL);
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Settings
        </h1>
        <p className="mt-1 text-sm text-[#9ca3af]">
          Configure the local FastAPI endpoint URL used by the Axios client.
        </p>
      </div>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Backend API Configuration</CardTitle>
          <CardDescription>
            Default from `VITE_API_BASE_URL`: {DEFAULT_API_BASE_URL}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSave} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[#d1d5db]">
                API Base URL
              </label>
              <input
                type="url"
                value={inputUrl}
                onChange={(e) => setInputUrl(e.target.value)}
                placeholder="http://127.0.0.1:8000"
                className="font-mono-num h-10 w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-3 text-sm text-white focus:border-[#3b82f6] focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit">Save Endpoint</Button>
              <Button
                type="button"
                variant="secondary"
                onClick={() => void refreshBackendStatus()}
              >
                <RefreshCw className="h-4 w-4" />
                Test Connection
              </Button>
              {saved && (
                <span className="inline-flex items-center gap-1.5 text-xs text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Saved
                </span>
              )}
            </div>

            <p className="text-xs text-[#6b7280]">
              Current status:{" "}
              <span className={backendOnline ? "text-emerald-400" : "text-red-400"}>
                {backendOnline ? "Connected & model loaded" : "Disconnected"}
              </span>
            </p>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
