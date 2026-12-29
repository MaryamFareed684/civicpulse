// Reads cases from the CivicPulse API (GET /cases and GET /cases/{id}, contracts.md section 10).
import { API_URL, ApiRequestError } from "./api";
import type { CaseEvent, CaseStatus, Role } from "./officerApi";

export type CaseModule = "complaint" | "emergency";

// contracts.md section 5 (Case)
export interface CaseRow {
  id: string;
  module: CaseModule;
  category: string;
  status: CaseStatus;
  urgency_score: number;
  urgency_reasons: string[];
  department: string | null;
  department_reason: string | null;
  report_ids: string[];
  report_count: number;
  lat: number;
  lng: number;
  assigned_to: string | null;
  resolution: unknown;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

// contracts.md section 3 (Report) and section 4 (AIResult), as officers see them
export interface CaseReport {
  report: {
    id: string;
    module: CaseModule;
    text: string | null;
    photo_urls: string[];
    lat: number;
    lng: number;
    language: string;
    created_at: string;
  };
  ai_result: {
    category: string;
    severity: number;
    summary: string;
    confidence: number;
    needs_human_review: boolean;
    model: string;
  } | null;
}

export interface CaseDetail {
  case: CaseRow;
  reports: CaseReport[];
  events: CaseEvent[];
}

export interface CaseFilters {
  module: string;
  status: string;
  category: string;
  department: string;
}

// DEVELOPMENT ONLY (separate from the report form's dev settings): when the API runs with AUTH_MODE=dev, set
// NEXT_PUBLIC_DASHBOARD_DEV_ROLE=officer (or admin) and NEXT_PUBLIC_DASHBOARD_DEV_ID in web/.env.local
// and the dashboard skips the login form. With AUTH_MODE=supabase the staff login is used.
const DEV_ROLE = process.env.NEXT_PUBLIC_DASHBOARD_DEV_ROLE ?? "";
const DEV_ID = process.env.NEXT_PUBLIC_DASHBOARD_DEV_ID ?? "";
export const usesDevLogin = (DEV_ROLE === "officer" || DEV_ROLE === "admin") && DEV_ID !== "";

function authHeaders(token: string | null): Record<string, string> {
  if (token) return { Authorization: `Bearer ${token}` };
  if (usesDevLogin) return { "X-User-Id": DEV_ID, "X-User-Role": DEV_ROLE as Role };
  return {};
}

async function get<T>(path: string, token: string | null): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { headers: authHeaders(token), cache: "no-store" });
  } catch {
    throw new ApiRequestError("network_error", "Could not reach the server. Is the API running?", 0);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // the server sent no JSON
  }
  if (!response.ok) {
    // Errors look like { "error": { "code": "...", "message": "..." } } (contracts.md)
    const error = (body as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiRequestError(
      error?.code ?? "request_failed",
      error?.message ?? `The server answered with an error (${response.status}).`,
      response.status
    );
  }
  return body as T;
}

export async function getCases(filters: CaseFilters, token: string | null): Promise<CaseRow[]> {
  const params = new URLSearchParams({ limit: "500" });
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  const data = await get<{ cases: CaseRow[] }>(`/cases?${params.toString()}`, token);
  return data.cases;
}

export function getCaseDetail(caseId: string, token: string | null): Promise<CaseDetail> {
  return get<CaseDetail>(`/cases/${encodeURIComponent(caseId)}`, token);
}
