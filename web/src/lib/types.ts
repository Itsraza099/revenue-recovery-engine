export type CaseStatus = "pending_review" | "approved" | "rejected" | "sent" | "recovered";

export type Draft = {
  failure_reason: string;
  urgency: "low" | "medium" | "high";
  email_subject: string;
  email_body: string;
  confidence: number;
};

export type RecoveryCase = {
  id: number;
  stripe_invoice_id: string;
  customer_name: string | null;
  customer_email: string;
  amount_pence: number;
  currency: string;
  payment_attempt: number | null;
  failure_detail: string | null;
  draft: Draft;
  final_subject: string | null;
  final_body: string | null;
  status: CaseStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  sent_at: string | null;
  recovered_at: string | null;
  created_at: string;
};

export const STATUS_LABEL: Record<CaseStatus, string> = {
  pending_review: "Needs review",
  approved: "Approved",
  rejected: "Rejected",
  sent: "Sent",
  recovered: "Recovered",
};

export const REASON_LABEL: Record<string, string> = {
  insufficient_funds: "Insufficient funds",
  card_expired: "Card expired",
  card_declined: "Card declined",
  authentication_required: "Needs 3-D Secure",
  unknown: "Reason unknown",
};

export function money(pence: number, currency = "gbp"): string {
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: currency.toUpperCase(),
  }).format(pence / 100);
}

export function ago(iso: string): string {
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  return `${Math.floor(seconds / 86400)} d ago`;
}
