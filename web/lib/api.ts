// Talks to the CivicPulse API (api/ folder, started with: python -m uvicorn main:app --reload).
import { getStoredToken } from "./auth";
import type { ReportCreate, ReportResponse } from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

// TEMPORARY identity for development. The API accepts these two headers only when
// AUTH_MODE=dev. With real login (AUTH_MODE=supabase) it ignores them and reads the
// login token instead, which is sent too whenever someone is logged in.
const DEV_USER_ID =
  process.env.NEXT_PUBLIC_DEV_USER_ID ?? "11111111-2222-4333-8444-555555555555";
const DEV_USER_ROLE = process.env.NEXT_PUBLIC_DEV_USER_ROLE ?? "citizen";

export class ApiRequestError extends Error {
  code: string;
  status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = "ApiRequestError";
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        "X-User-Id": DEV_USER_ID,
        "X-User-Role": DEV_USER_ROLE,
        ...(getStoredToken() ? { Authorization: `Bearer ${getStoredToken()}` } : {}),
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new ApiRequestError(
      "network_error",
      "Could not reach the server. Check your connection and try again.",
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

// Sends one photo or voice note. Returns the web address to put in the report.
export async function uploadFile(
  file: Blob,
  kind: "photo" | "voice",
  filename: string
): Promise<string> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("file", file, filename);
  // No Content-Type header here: the browser adds it, with the multipart boundary.
  const result = await request<{ url: string }>("/uploads", { method: "POST", body: form });
  return result.url;
}

export function createReport(payload: ReportCreate): Promise<ReportResponse> {
  return request<ReportResponse>("/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getReport(id: string): Promise<ReportResponse> {
  return request<ReportResponse>(`/reports/${encodeURIComponent(id)}`);
}
