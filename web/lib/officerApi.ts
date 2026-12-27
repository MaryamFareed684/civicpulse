// Calls the CivicPulse API as a logged-in staff member (Authorization: Bearer <token>).
import { API_URL, ApiRequestError } from "./api";

export type Role = "citizen" | "officer" | "volunteer" | "admin";
export type CaseStatus =
  | "reported"
  | "verified"
  | "assigned"
  | "in_progress"
  | "resolved"
  | "rejected";

export interface Me {
  id: string;
  role: Role;
}

// contracts.md section 6
export interface CaseEvent {
  id: string;
  case_id: string;
  from_status: CaseStatus;
  to_status: CaseStatus;
  actor_id: string;
  actor_role: Role;
  note: string | null;
  created_at: string;
}

export interface TransitionBody {
  to_status: CaseStatus;
  note?: string;
  assigned_to?: string;
}

async function call<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiRequestError(
      "network_error",
      "Could not reach the server. Is the API running?",
      0
    );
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

export function getMe(token: string): Promise<Me> {
  return call<Me>("/me", token);
}

export function getEvents(
  caseId: string,
  token: string
): Promise<{ case_id: string; events: CaseEvent[] }> {
  return call(`/cases/${encodeURIComponent(caseId)}/events`, token);
}

export function transitionCase(caseId: string, body: TransitionBody, token: string) {
  return call(`/cases/${encodeURIComponent(caseId)}/transition`, token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
