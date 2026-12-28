import type { DemoBatchSample } from "@/types/api";

/**
 * Sample INPUT payloads only (NO fabricated predictions or historical records).
 * Users explicitly submit these to the live FastAPI backend to obtain real scores.
 */
export const DEMO_INPUT_SAMPLES: DemoBatchSample[] = [
  {
    label: "Full-Balance Transfer (Demo Input)",
    description: "Transfers 100% of origin account balance at 14:00.",
    transaction: {
      transaction_type: "TRANSFER",
      amount: 250000,
      oldbalance_org: 250000,
      hour: 14,
    },
  },
  {
    label: "Large Night Cash-Out (Demo Input)",
    description: "High-ratio cash-out draining account at 03:00.",
    transaction: {
      transaction_type: "CASH_OUT",
      amount: 420000,
      oldbalance_org: 420000,
      hour: 3,
    },
  },
  {
    label: "Routine Merchant Payment (Demo Input)",
    description: "Small everyday payment from healthy balance at 11:00.",
    transaction: {
      transaction_type: "PAYMENT",
      amount: 45.5,
      oldbalance_org: 5200,
      hour: 11,
    },
  },
  {
    label: "Account Cash-In Deposit (Demo Input)",
    description: "Standard deposit transaction at 16:00.",
    transaction: {
      transaction_type: "CASH_IN",
      amount: 1200,
      oldbalance_org: 850,
      hour: 16,
    },
  },
  {
    label: "Small Debit (Demo Input)",
    description: "Minor debit transaction at 09:00.",
    transaction: {
      transaction_type: "DEBIT",
      amount: 75,
      oldbalance_org: 3100,
      hour: 9,
    },
  },
];
