"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiRequestError } from "../lib/api";
import { getStoredToken, login, LoginError, logout } from "../lib/auth";
import {
  type CaseEvent,
  type CaseStatus,
  type Me,
  type Role,
  type TransitionBody,
  getEvents,
  getMe,
  transitionCase,
} from "../lib/officerApi";

// ONE mock case for now. It is a real row in the database (see dev_seed_cases.sql).
// When Member 2's GET /cases/{id} exists, load the case from there instead.
const MOCK_CASE = {
  id: "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a",
  category: "road_damage",
  department: "roads",
  summary: "Large pothole on a main road causing bike slips (12 reports)",
  urgency_score: 64,
};

interface Action {
  label: string;
  from: CaseStatus;
  to: CaseStatus;
  roles: Role[];
  needsNote?: boolean;
  needsAssignee?: boolean;
}

// Same rules as docs/status-flow.md. The API is the real judge; this list only
// decides which buttons to show. Resolving needs an after photo (next week).
const ACTIONS: Action[] = [
  { label: "Verify", from: "reported", to: "verified", roles: ["officer", "admin"] },
  { label: "Reject", from: "reported", to: "rejected", roles: ["officer", "admin"], needsNote: true },
  { label: "Assign", from: "verified", to: "assigned", roles: ["officer", "admin"], needsAssignee: true },
  { label: "Start work", from: "assigned", to: "in_progress", roles: ["officer", "admin"] },
];

const STATUS_LABEL: Record<CaseStatus, string> = {
  reported: "Reported",
  verified: "Verified",
  assigned: "Assigned",
  in_progress: "In progress",
  resolved: "Resolved",
  rejected: "Rejected",
};

function messageOf(err: unknown): string {
  if (err instanceof ApiRequestError) return err.message;
  return "Something went wrong. Please try again.";
}

const inputClass =
  "w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700";
const buttonClass =
  "rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50";

export function OfficerPanel() {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [events, setEvents] = useState<CaseEvent[]>([]);
  const [eventsNote, setEventsNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const refresh = useCallback(async (tk: string) => {
    try {
      const who = await getMe(tk);
      setMe(who);
      try {
        const history = await getEvents(MOCK_CASE.id, tk);
        setEvents(history.events);
        setEventsNote(null);
      } catch (err) {
        setEvents([]);
        setEventsNote(messageOf(err));
      }
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 401) {
        logout();
        setToken(null);
        setMe(null);
        setError("Your session has expired. Please log in again.");
      } else {
        setError(messageOf(err));
      }
    }
  }, []);

  // Read a saved login once, after the page has loaded in the browser
  useEffect(() => {
    setToken(getStoredToken());
    setReady(true);
  }, []);

  useEffect(() => {
    if (token) void refresh(token);
  }, [token, refresh]);

  async function onLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const tk = await login(email.trim(), password);
      setPassword("");
      setToken(tk);
    } catch (err) {
      setError(err instanceof LoginError ? err.message : messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  function onLogout() {
    logout();
    setToken(null);
    setMe(null);
    setEvents([]);
    setMessage(null);
    setError(null);
  }

  async function run(action: Action, assigneeValue: string) {
    if (!token) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const body: TransitionBody = { to_status: action.to };
      if (action.needsNote) body.note = note.trim();
      if (action.needsAssignee) body.assigned_to = assigneeValue.trim();
      await transitionCase(MOCK_CASE.id, body, token);
      setMessage(`Done: ${action.label}.`);
      setNote("");
      await refresh(token);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return null;

  if (!token) {
    return (
      <form onSubmit={onLogin} className="space-y-3 rounded-lg border border-zinc-300 p-4 dark:border-zinc-700">
        <h2 className="text-lg font-medium">Staff login</h2>
        <input
          className={inputClass}
          type="email"
          placeholder="Email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <input
          className={inputClass}
          type="password"
          placeholder="Password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <button className={buttonClass} type="submit" disabled={busy}>
          {busy ? "Logging in..." : "Log in"}
        </button>
      </form>
    );
  }

  const currentStatus: CaseStatus = events.length ? events[events.length - 1].to_status : "reported";
  const available = me ? ACTIONS.filter((a) => a.from === currentStatus && a.roles.includes(me.role)) : [];
  const assigneeValue = assignee || me?.id || "";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between text-sm">
        <span>
          Signed in as <strong>{me ? me.role : "..."}</strong>
        </span>
        <button className="underline" onClick={onLogout}>
          Log out
        </button>
      </div>

      <section className="space-y-2 rounded-lg border border-zinc-300 p-4 dark:border-zinc-700">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-medium">{MOCK_CASE.summary}</h2>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              {MOCK_CASE.category} · {MOCK_CASE.department} · urgency {MOCK_CASE.urgency_score}
            </p>
          </div>
          <span className="shrink-0 rounded-full bg-zinc-200 px-3 py-1 text-sm font-medium dark:bg-zinc-800">
            {STATUS_LABEL[currentStatus]}
          </span>
        </div>

        {message && <p role="status" className="text-sm text-green-600">{message}</p>}
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

        {me && me.role !== "officer" && me.role !== "admin" && (
          <p className="text-sm">Your role ({me.role}) cannot change cases.</p>
        )}
        {me && (me.role === "officer" || me.role === "admin") && available.length === 0 && (
          <p className="text-sm">No actions are available for this status yet.</p>
        )}

        <div className="space-y-3 pt-2">
          {available.map((action) => (
            <div key={action.label} className="space-y-2">
              {action.needsNote && (
                <textarea
                  className={inputClass}
                  placeholder="Reason (required to reject)"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  rows={2}
                />
              )}
              {action.needsAssignee && (
                <input
                  className={inputClass}
                  placeholder="Assignee id (a user UUID)"
                  value={assigneeValue}
                  onChange={(e) => setAssignee(e.target.value)}
                />
              )}
              <button
                className={buttonClass}
                disabled={
                  busy ||
                  (action.needsNote && note.trim() === "") ||
                  (action.needsAssignee && assigneeValue.trim() === "")
                }
                onClick={() => void run(action, assigneeValue)}
              >
                {action.label}
              </button>
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">History</h2>
        {eventsNote && <p className="text-sm text-zinc-600 dark:text-zinc-400">{eventsNote}</p>}
        {!eventsNote && events.length === 0 && (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">No changes yet.</p>
        )}
        <ol className="space-y-2">
          {events.map((e) => (
            <li key={e.id} className="rounded-md border border-zinc-300 p-3 text-sm dark:border-zinc-700">
              <div>
                {STATUS_LABEL[e.from_status]} → <strong>{STATUS_LABEL[e.to_status]}</strong> by {e.actor_role}
              </div>
              <div className="text-zinc-600 dark:text-zinc-400">
                {new Date(e.created_at).toLocaleString()}
                {e.note ? ` · ${e.note}` : ""}
              </div>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
