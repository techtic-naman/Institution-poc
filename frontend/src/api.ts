// A build talks to the address it was opened from. Set VITE_API_URL only if the API runs somewhere else.
const BASE_URL: string = import.meta.env.VITE_API_URL ?? (import.meta.env.PROD ? "" : "http://localhost:8000");
const TOKEN_KEY = "poc-session";

export type Source = "staff_confirmed" | "user_entered" | "ai_extracted" | "none";
export type FieldValue = string | number | null;

export interface User { name: string; email: string; role: string }
export interface Tracked { source: Source; value: FieldValue; by?: string; at?: string; evidence?: string | null; ai_value?: FieldValue }
export interface HistoryEvent { at: string; by: string; action: string; details: Record<string, unknown> }

export interface EnquiryRow {
  id: number; ref: string; received_at: string; source_channel: string; referral_partner_name: string | null;
  contact_name: string | null; status: string; classification: Tracked; property_location: string | null;
  expected_closing_date: string | null; priority: { label: string; reasons: string[] }; missing_count: number;
  needs_human_review: boolean;
}
export interface Enquiry extends EnquiryRow {
  contact_email: string | null; contact_phone: string | null; contact_role: string | null; exchange_type: string | null;
  currency: string; narrative: string; fields: Record<string, Tracked>;
  missing_information: { field: string; reason: string }[]; review_reasons: string[];
  reviewed_by: string | null; reviewed_at: string | null; email_draft: string; email_draft_edited: boolean;
  analysis: {
    confidence: number; evidence: string[]; recommended_actions: string[]; model: string; prompt_version: string;
    created_at: string; run_count: number;
  } | null;
  history: HistoryEvent[];
}

export interface CaseException {
  id: number; case_id: number; case_ref: string; case_owner: string | null; rule_id: string; title: string;
  severity: string; reason: string; standard_action: string; status: string; note: string | null;
  handled_by: string | null; created_at: string; resolved_at: string | null; ai_explanation: string | null;
  ai_action: string | null; ai_generated_at: string | null; ai_prompt_version: string | null;
}
export interface CaseRow {
  id: number; ref: string; exchange_type: string; case_owner: string | null; identification_deadline: string | null;
  completion_deadline: string | null; manual_review_required: boolean; proposed_rule: boolean; overridden: boolean;
  identification_status: string; replacement_property_status: string; top_severity: string | null;
  active_exceptions: number; last_updated_at: string;
}
export interface Deadline {
  calculated: string | null; in_force: string | null;
  override: { value: string; original: string | null; reason: string; by: string; at: string; outdated: boolean } | null;
}
export interface Task { description: string; owner: string | null; due_date: string | null; status: "open" | "done" }
export interface ExchangeCase extends CaseRow {
  relinquished_transfer_date: string | null; replacement_acquisition_date: string | null;
  tax_return_due_date: string | null; identification_received_date: string | null;
  next_expected_milestone: { text: string; date: string } | null; open_tasks: Task[]; notes: string;
  calculation: { basis: string; rule_version: string; shortened: boolean; check_tax_year: boolean; inputs: Record<string, string | null>; created_at: string; count: number };
  deadlines: { identification: Deadline; completion: Deadline };
  override_history: { field: string; original: string | null; value: string | null; reason: string; by: string; at: string }[];
  milestones: { type: string; description: string; due_date: string | null; status: string; confirmed_at: string | null }[];
  exceptions: CaseException[]; history: HistoryEvent[];
}

export interface Dashboard {
  as_of: string;
  enquiries: { total: number; by_status: Record<string, number>; by_priority: Record<string, number>; by_classification: Record<string, number>; needs_human_review: number };
  cases: { total: number; manual_review_required: number; with_exceptions: number; exceptions_by_severity: Record<string, number> };
  enquiries_to_review: EnquiryRow[]; top_exceptions: CaseException[];
  upcoming_deadlines: { case_id: number; case_ref: string; kind: string; date: string; days: number; proposed_rule: boolean }[];
}
export interface DailyReport {
  date: string; active: number; cases_requiring_attention: number; new_today: number; acknowledged: number;
  resolved_today: number; cleared_today: number; groups: { severity: string; exceptions: CaseException[] }[];
}
export interface Reference {
  referral_partners: { name: string; type: string }[]; email_examples: { kind: string; text: string }[];
  case_owners: string[]; business_timezone: string; today: string;
}
export interface AdminSettings {
  thresholds: { name: string; value: number; default: number; min: number; max: number }[];
  date_rules: { name: "reverse" | "improvement"; enabled: boolean; version: string }[];
  deadline_rule_version: string; exception_rules: { rule_id: string; title: string; action: string }[];
  ai: { model: string; runs: number; failed: number; input_tokens: number; output_tokens: number };
}
export interface ImportResult { imported: number; rejected: number; rejected_rows: { row: number; errors: string[] }[] }

export const session = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};
let onSignedOut = () => {};
export const whenSignedOut = (fn: () => void) => { onSignedOut = fn; };

function message(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${String(d.loc?.slice(1).join(" ") || "form").replace(/_/g, " ")}: ${d.msg}`).join(". ");
  }
  if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
  return `The server returned an error (${status}).`;
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = session.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new Error("The server cannot be reached. Check that it is running, then try again.");
  }
  if (!res.ok) {
    if (res.status === 401 && token) { session.clear(); onSignedOut(); }
    const body = await res.json().catch(() => null);
    throw new Error(message(body?.detail, res.status));
  }
  return res;
}
const get = async <T,>(path: string): Promise<T> => (await send(path)).json();
const write = async <T,>(method: string, path: string, body?: unknown): Promise<T> =>
  (await send(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })).json();
const query = (params: Record<string, string>) => {
  const used = Object.entries(params).filter(([, v]) => v);
  return used.length ? `?${new URLSearchParams(used)}` : "";
};

export const api = {
  login: (email: string, password: string) => write<{ token: string; user: User }>("POST", "/api/auth/login", { email, password }),
  demoLogin: () => get<{ password: string | null }>("/api/auth/demo"),
  me: () => get<User>("/api/auth/me"),
  reference: () => get<Reference>("/api/reference"),
  dashboard: () => get<Dashboard>("/api/dashboard/summary"),
  dailyReport: () => get<DailyReport>("/api/reports/daily-exceptions"),
  enquiries: (filters: Record<string, string>) => get<EnquiryRow[]>(`/api/enquiries${query(filters)}`),
  enquiry: (id: number) => get<Enquiry>(`/api/enquiries/${id}`),
  createEnquiry: (body: unknown) => write<Enquiry>("POST", "/api/enquiries", body),
  analyse: (id: number) => write<Enquiry>("POST", `/api/enquiries/${id}/analyze`),
  editEnquiry: (id: number, body: unknown) => write<Enquiry>("PATCH", `/api/enquiries/${id}`, body),
  cases: (filters: Record<string, string>) => get<CaseRow[]>(`/api/exchange-cases${query(filters)}`),
  case: (id: number) => get<ExchangeCase>(`/api/exchange-cases/${id}`),
  createCase: (body: unknown) => write<ExchangeCase>("POST", "/api/exchange-cases", body),
  editCase: (id: number, body: unknown) => write<ExchangeCase>("PATCH", `/api/exchange-cases/${id}`, body),
  explainCase: (id: number) => write<ExchangeCase>("POST", `/api/exchange-cases/${id}/evaluate`),
  override: (id: number, body: unknown) => write<ExchangeCase>("POST", `/api/exchange-cases/${id}/overrides`, body),
  handleException: (id: number, body: unknown) => write<CaseException>("PATCH", `/api/exceptions/${id}`, body),
  adminSettings: () => get<AdminSettings>("/api/admin/settings"),
  saveThresholds: (body: Record<string, number>) => write<AdminSettings>("PUT", "/api/admin/thresholds", body),
  saveDateRules: (body: Partial<Record<"reverse" | "improvement", boolean>>) => write<AdminSettings>("PUT", "/api/admin/date-rules", body),
  reset: () => write<{ loaded: { enquiries: number; exchange_cases: number } }>("POST", "/api/admin/reset"),
  importCsv: async (kind: "enquiries" | "exchange-cases", file: File): Promise<ImportResult> => {
    const body = new FormData();
    body.append("file", file);
    return (await send(`/api/${kind}/import`, { method: "POST", body })).json();
  },
  testData: async () => (await send("/api/test-data.zip")).blob(),
  template: async (kind: "enquiries" | "cases") => (await send(`/api/templates/${kind}.csv`)).blob(),
};
