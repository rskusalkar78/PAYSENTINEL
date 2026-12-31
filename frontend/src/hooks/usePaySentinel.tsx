import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { useAuth } from "@/hooks/useAuth";
import {
  extractApiError,
  getStoredApiBaseUrl,
  paysentinelApi,
  setStoredApiBaseUrl,
} from "@/services/api";
import type {
  HealthResponse,
  ModelInfoResponse,
  PredictionResponse,
  SessionPredictionRecord,
  TransactionRequest,
} from "@/types/api";

interface PaySentinelContextValue {
  apiBaseUrl: string;
  updateApiBaseUrl: (url: string) => void;
  health: HealthResponse | null;
  modelInfo: ModelInfoResponse | null;
  backendOnline: boolean;
  isCheckingBackend: boolean;
  backendError: string | null;
  refreshBackendStatus: () => Promise<void>;
  history: SessionPredictionRecord[];
  latestExplained: SessionPredictionRecord | null;
  recordPrediction: (
    request: TransactionRequest,
    response: PredictionResponse
  ) => SessionPredictionRecord;
  clearHistory: () => void;
}

const PaySentinelContext = createContext<PaySentinelContextValue | null>(null);

export function PaySentinelProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated } = useAuth();
  const [apiBaseUrl, setApiBaseUrl] = useState<string>(getStoredApiBaseUrl());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [modelInfo, setModelInfo] = useState<ModelInfoResponse | null>(null);
  const [isCheckingBackend, setIsCheckingBackend] = useState<boolean>(true);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [history, setHistory] = useState<SessionPredictionRecord[]>([]);
  const [latestExplained, setLatestExplained] =
    useState<SessionPredictionRecord | null>(null);

  const refreshBackendStatus = useCallback(async () => {
    setIsCheckingBackend(true);
    setBackendError(null);
    try {
      const healthRes = await paysentinelApi.getHealth();
      setHealth(healthRes);
      if (isAuthenticated) {
        const modelRes = await paysentinelApi.getModelInfo();
        setModelInfo(modelRes);
      } else {
        setModelInfo(null);
      }
    } catch (err) {
      setHealth(null);
      setModelInfo(null);
      setBackendError(extractApiError(err));
    } finally {
      setIsCheckingBackend(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void refreshBackendStatus();
  }, [refreshBackendStatus, apiBaseUrl]);

  const updateApiBaseUrl = useCallback((url: string) => {
    const cleaned = url.trim().replace(/\/+$/, "");
    setStoredApiBaseUrl(cleaned);
    setApiBaseUrl(cleaned);
  }, []);

  const recordPrediction = useCallback(
    (request: TransactionRequest, response: PredictionResponse) => {
      const entry: SessionPredictionRecord = {
        id: `TX-${Date.now().toString(36).toUpperCase()}-${Math.floor(
          Math.random() * 900 + 100
        )}`,
        timestamp: new Date().toISOString(),
        request,
        response,
        source: "LIVE_API",
      };
      setHistory((prev) => [entry, ...prev].slice(0, 200));
      if (response.explanation) {
        setLatestExplained(entry);
      }
      return entry;
    },
    []
  );

  const clearHistory = useCallback(() => {
    setHistory([]);
    setLatestExplained(null);
  }, []);

  return (
    <PaySentinelContext.Provider
      value={{
        apiBaseUrl,
        updateApiBaseUrl,
        health,
        modelInfo,
        backendOnline: Boolean(health?.status === "ok" && health?.model_loaded),
        isCheckingBackend,
        backendError,
        refreshBackendStatus,
        history,
        latestExplained,
        recordPrediction,
        clearHistory,
      }}
    >
      {children}
    </PaySentinelContext.Provider>
  );
}

export function usePaySentinel(): PaySentinelContextValue {
  const ctx = useContext(PaySentinelContext);
  if (!ctx) {
    throw new Error("usePaySentinel must be used within PaySentinelProvider");
  }
  return ctx;
}
