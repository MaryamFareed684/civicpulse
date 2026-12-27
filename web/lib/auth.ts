// Real login for staff (officers, volunteers, admins). Talks to Supabase Auth directly.
// The publishable key is made for browsers. The SECRET key must never be used here.
const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/$/, "");
const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";
const TOKEN_KEY = "civicpulse_token";

export class LoginError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LoginError";
  }
}

export async function login(email: string, password: string): Promise<string> {
  if (!SUPABASE_URL || !PUBLISHABLE_KEY) {
    throw new LoginError(
      "Login is not set up. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY " +
        "to web/.env.local and restart npm run dev."
    );
  }
  let response: Response;
  try {
    response = await fetch(`${SUPABASE_URL}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: { apikey: PUBLISHABLE_KEY, "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new LoginError("Could not reach the login service. Check your connection.");
  }
  if (!response.ok) {
    const text = await response.text();
    if (text.includes("Invalid API key")) {
      throw new LoginError("The login key in web/.env.local is wrong. Copy it again from Supabase.");
    }
    throw new LoginError("Wrong email or password.");
  }
  const data = (await response.json()) as { access_token: string };
  sessionStorage.setItem(TOKEN_KEY, data.access_token);
  return data.access_token;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem(TOKEN_KEY);
}

export function logout(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}
