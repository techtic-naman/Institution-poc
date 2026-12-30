import type { FieldValue } from "./api";

export const DISCLAIMER =
  "PoC only. AI outputs and dates are decision-support suggestions, not tax or legal advice or compliance determinations. " +
  "Verify all exchange dates and actions with authorized Institutional 1031 personnel and qualified tax / legal advisors.";

const LABELS: Record<string, string> = {
  deferred_exchange: "Deferred / forward", reverse_exchange: "Reverse", improvement_exchange: "Improvement",
  general_consultation: "General / consultation", other_unclear: "Other / unclear", not_analysed: "Not analysed",
  urgent_review: "Urgent review", priority_review: "Priority review", standard_review: "Standard review",
  not_assessed: "Not assessed", new: "New", analysed: "Analysed", analysis_failed: "Analysis failed", reviewed: "Reviewed",
  critical: "Critical", action_required: "Action required", data_validation: "Data check", data_incomplete: "Data incomplete", stale: "Stale",
  received_confirmed: "Received / confirmed", not_applicable: "N/A", title_escrow: "Title / escrow", cpa: "CPA",
  property_location: "Property location", estimated_value: "Estimated value", expected_closing_date: "Expected closing date",
  closing_timing_text: "Closing timing (as written)", relinquished_sale_status: "Sale status of current property",
  improvement_scope: "Planned improvements", exchange_type: "Exchange type", classification: "Enquiry type",
  id: "Identification", identification_warning_days: "Identification warning (days before)",
  completion_warning_days: "Completion warning (days before)", stale_case_days: "Stale case (days without update)",
  near_closing_days: "Near closing date (days before)", min_confidence_percent: "Lowest AI confidence without review (%)",
};
export const label = (key: string | null | undefined): string => {
  if (!key) return "Not recorded";
  const words = key.replace(/_/g, " ");
  return LABELS[key] ?? words.charAt(0).toUpperCase() + words.slice(1);
};

export const OPTIONS = {
  classification: ["deferred_exchange", "reverse_exchange", "improvement_exchange", "general_consultation", "other_unclear"],
  priority: ["urgent_review", "not_assessed", "priority_review", "standard_review"],
  enquiryStatus: ["new", "analysed", "analysis_failed", "reviewed"],
  stage: ["exploring", "under_contract", "closing_scheduled", "sold", "unknown"],
  source: ["website", "email", "phone", "referral_partner", "other"],
  role: ["investor", "broker", "cpa", "attorney", "title_escrow", "wealth_manager", "other"],
  exchangeType: ["deferred", "reverse", "improvement", "unknown"],
  severity: ["critical", "action_required", "data_validation", "data_incomplete", "stale"],
  identification: ["not_started", "in_progress", "submitted", "received_confirmed", "not_applicable", "unknown"],
  replacement: ["not_identified", "identified", "under_contract", "closing_scheduled", "closed", "unknown"],
};

/** Calendar dates have no time zone, so they are formatted as UTC and never shift by a day. */
export const day = (iso: string | null | undefined): string =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", year: "numeric", month: "short", day: "numeric" }) : "\u2014";

/** Moments are shown in the viewer's time zone, and say which one. */
export const moment = (iso: string | null | undefined): string =>
  iso ? new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }) : "\u2014";

export const money = (n: number, currency = "USD") =>
  n.toLocaleString("en-US", { style: "currency", currency, maximumFractionDigits: 0 });

export function shown(field: string, value: FieldValue, currency = "USD"): string {
  if (value === null || value === "" || value === "unknown") return "Unknown";
  if (field === "estimated_value") return money(Number(value), currency);
  if (field === "expected_closing_date") return day(String(value));
  if (field === "transaction_stage" || field === "classification") return label(String(value));
  return String(value);
}
