import { useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import type { TransactionRequest, TransactionType } from "@/types/api";
import { DEMO_INPUT_SAMPLES } from "@/utils/demoSamples";
import { Button } from "@/components/ui/button";

const TX_TYPES: TransactionType[] = [
  "TRANSFER",
  "CASH_OUT",
  "PAYMENT",
  "CASH_IN",
  "DEBIT",
];

interface TransactionFormProps {
  onSubmit: (payload: TransactionRequest, includeExplanation: boolean) => Promise<void>;
  isLoading: boolean;
}

export function TransactionForm({ onSubmit, isLoading }: TransactionFormProps) {
  const [transactionType, setTransactionType] = useState<TransactionType>("TRANSFER");
  const [amount, setAmount] = useState<string>("250000");
  const [oldbalanceOrg, setOldbalanceOrg] = useState<string>("250000");
  const [hour, setHour] = useState<string>("14");
  const [includeShap, setIncludeShap] = useState<boolean>(true);
  const [validationError, setValidationError] = useState<string | null>(null);

  const applySample = (tx: TransactionRequest) => {
    setTransactionType(tx.transaction_type);
    setAmount(String(tx.amount));
    setOldbalanceOrg(String(tx.oldbalance_org));
    setHour(String(tx.hour ?? 12));
    setValidationError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    const amt = Number(amount);
    const bal = Number(oldbalanceOrg);
    const hr = Number(hour);

    if (!Number.isFinite(amt) || amt <= 0) {
      setValidationError("Amount must be strictly greater than 0.");
      return;
    }
    if (!Number.isFinite(bal) || bal < 0) {
      setValidationError("Origin balance must be 0 or greater.");
      return;
    }
    if (!Number.isInteger(hr) || hr < 0 || hr > 23) {
      setValidationError("Hour must be an integer between 0 and 23.");
      return;
    }

    await onSubmit(
      {
        transaction_type: transactionType,
        amount: amt,
        oldbalance_org: bal,
        hour: hr,
      },
      includeShap
    );
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div>
        <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-[#6b7280]">
          Load Demo Input Sample (No Prefilled Results)
        </p>
        <div className="flex flex-wrap gap-2">
          {DEMO_INPUT_SAMPLES.slice(0, 3).map((sample) => (
            <button
              key={sample.label}
              type="button"
              onClick={() => applySample(sample.transaction)}
              className="rounded-md border border-[#2d3a54] bg-[#161f33] px-2.5 py-1 text-xs text-[#d1d5db] transition-colors hover:border-[#3b82f6]/50 hover:text-white cursor-pointer"
            >
              {sample.label.replace(" (Demo Input)", "")}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1.5 block text-xs font-medium text-[#d1d5db]">
            Transaction Type
          </label>
          <select
            value={transactionType}
            onChange={(e) => setTransactionType(e.target.value as TransactionType)}
            className="h-10 w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-3 text-sm text-white focus:border-[#3b82f6] focus:outline-none"
          >
            {TX_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-medium text-[#d1d5db]">
            Hour of Day (0–23)
          </label>
          <input
            type="number"
            min={0}
            max={23}
            step={1}
            value={hour}
            onChange={(e) => setHour(e.target.value)}
            className="font-mono-num h-10 w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-3 text-sm text-white focus:border-[#3b82f6] focus:outline-none"
          />
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-medium text-[#d1d5db]">
            Amount ($)
          </label>
          <input
            type="number"
            min={0.01}
            step="any"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            className="font-mono-num h-10 w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-3 text-sm text-white focus:border-[#3b82f6] focus:outline-none"
          />
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-medium text-[#d1d5db]">
            Origin Balance Before Tx ($)
          </label>
          <input
            type="number"
            min={0}
            step="any"
            value={oldbalanceOrg}
            onChange={(e) => setOldbalanceOrg(e.target.value)}
            className="font-mono-num h-10 w-full rounded-lg border border-[#2d3a54] bg-[#0b0f19] px-3 text-sm text-white focus:border-[#3b82f6] focus:outline-none"
          />
        </div>
      </div>

      <label className="flex items-center gap-2.5 text-xs text-[#d1d5db] cursor-pointer">
        <input
          type="checkbox"
          checked={includeShap}
          onChange={(e) => setIncludeShap(e.target.checked)}
          className="h-4 w-4 rounded border-[#2d3a54] bg-[#0b0f19] accent-[#3b82f6]"
        />
        <span className="flex items-center gap-1.5">
          <Sparkles className="h-3.5 w-3.5 text-[#60a5fa]" />
          Request SHAP TreeExplainer attribution (`?include_explanation=true`)
        </span>
      </label>

      {validationError && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {validationError}
        </div>
      )}

      <Button type="submit" disabled={isLoading} className="w-full h-10">
        {isLoading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            Scoring via FastAPI...
          </>
        ) : (
          "Evaluate Transaction Risk"
        )}
      </Button>
    </form>
  );
}
