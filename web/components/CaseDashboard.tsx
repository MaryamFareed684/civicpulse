"use client";

import dynamic from "next/dynamic";
import { type FormEvent, useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { ApiRequestError } from "../lib/api";
import { getStoredToken, login, LoginError, logout } from "../lib/auth";
import { CATEGORIES, DEPARTMENTS, MODULES, nice, STATUSES, STATUS_LABEL, URGENCY_LEGEND, urgencyColor } from "../lib/caseStyle";
import { type CaseFilters, type CaseRow, getCases, usesDevLogin } from "../lib/casesApi";
import CaseDetails from "./CaseDetails";

// Leaflet only works in the browser, so the map is never rendered on the server
const CaseMap = dynamic(() => import("./CaseMap"), {
  ssr: false,
  loading: () => <div className="h-80 w-full animate-pulse rounded-lg bg-slate-200 lg:h-[32rem]" />,
});

// The login token lives in sessionStorage (web/lib/auth.ts). This tells the page when it changes.
const tokenListeners = new Set<() => void>();
function subscribeToken(listener: () => void) {
  tokenListeners.add(listener);
  return () => {
    tokenListeners.delete(listener);
  };
}
function tokenChanged() {
  tokenListeners.forEach((listener) => listener());
}
const noSubscription = () => () => {};

const EMPTY_FILTERS: CaseFilters = { module: "", status: "", category: "", department: "" };
const inputClass = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm";

function messageOf(err: unknown): string {
  return err instanceof ApiRequestError ? err.message : "Something went wrong. Please try again.";
}

function FilterSelect(props: {
  label: string;
  value: string;
  options: string[];
  format?: (v: string) => string;
  onChange: (v: string) => void;
}) {
  const format = props.format ?? nice;
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{props.label}</span>
      <select className={inputClass} value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        <option value="">All</option>
        {props.options.map((o) => (
          <option key={o} value={o}>{format(o)}</option>
        ))}
      </select>
    </label>
  );
}

type Result = { key: string; cases: CaseRow[]; error: string | null };

export default function CaseDashboard() {
  const ready = useSyncExternalStore(noSubscription, () => true, () => false); // true once in the browser
  const token = useSyncExternalStore(subscribeToken, getStoredToken, () => null);
  const [filters, setFilters] = useState<CaseFilters>(EMPTY_FILTERS);
  const [result, setResult] = useState<Result | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  const signedIn = usesDevLogin || token !== null;
  // Which request the screen is waiting for. Results of an older request are never shown as current.
  const requestKey = [token ?? "dev", filters.module, filters.status, filters.category, filters.department, reloadKey].join("|");
  const loading = ready && signedIn && result?.key !== requestKey;
  const cases = result?.cases ?? [];
  const error = (result?.key === requestKey ? result.error : null) ?? notice;

  const expire = useCallback(() => {
    logout();
    tokenChanged();
    setSelectedId(null);
    setNotice("Your session has expired. Please log in again.");
  }, []);

  useEffect(() => {
    if (!ready || !signedIn) return;
    let cancelled = false;
    getCases(filters, token)
      .then((rows) => {
        if (!cancelled) setResult({ key: requestKey, cases: rows, error: null });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiRequestError && err.status === 401 && token) return expire();
        setResult({ key: requestKey, cases: [], error: messageOf(err) });
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey already covers every input below
  }, [ready, signedIn, requestKey, expire]);

  async function onLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await login(email.trim(), password);
      tokenChanged();
      setPassword("");
    } catch (err) {
      setNotice(err instanceof LoginError ? err.message : messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  function setFilter(key: keyof CaseFilters, value: string) {
    setFilters((f) => ({ ...f, [key]: value }));
    setSelectedId(null);
  }

  if (!ready) return null;

  if (!signedIn) {
    return (
      <form onSubmit={onLogin} className="mx-auto max-w-sm space-y-3 rounded-lg border border-slate-300 bg-white p-4">
        <h1 className="text-lg font-semibold">Staff login</h1>
        <p className="text-sm text-slate-600">Officers and admins can see the case dashboard.</p>
        <input className={inputClass} type="email" placeholder="Email" autoComplete="username" value={email}
          onChange={(e) => setEmail(e.target.value)} required />
        <input className={inputClass} type="password" placeholder="Password" autoComplete="current-password" value={password}
          onChange={(e) => setPassword(e.target.value)} required />
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <button className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50" type="submit" disabled={busy}>
          {busy ? "Logging in..." : "Log in"}
        </button>
      </form>
    );
  }

  return (
    // The page container is narrow, so this block widens itself to use the screen
    <div className="relative left-1/2 w-[min(72rem,calc(100vw-2rem))] -translate-x-1/2 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">Officer dashboard</h1>
          <p className="text-sm text-slate-600" role="status">
            {loading ? "Loading cases..." : `${cases.length} case${cases.length === 1 ? "" : "s"}, most urgent first`}
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <button className="rounded-md border border-slate-300 bg-white px-3 py-1.5" onClick={() => setReloadKey((k) => k + 1)}>
            Refresh
          </button>
          {token && (
            <button className="underline" onClick={() => { logout(); tokenChanged(); setResult(null); setSelectedId(null); }}>
              Log out
            </button>
          )}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FilterSelect label="Module" value={filters.module} options={MODULES} onChange={(v) => setFilter("module", v)} />
        <FilterSelect label="Status" value={filters.status} options={STATUSES}
          format={(v) => STATUS_LABEL[v as keyof typeof STATUS_LABEL]} onChange={(v) => setFilter("status", v)} />
        <FilterSelect label="Category" value={filters.category} options={CATEGORIES} onChange={(v) => setFilter("category", v)} />
        <FilterSelect label="Department" value={filters.department} options={DEPARTMENTS} onChange={(v) => setFilter("department", v)} />
      </div>

      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <div className="grid gap-4 lg:grid-cols-5">
        <div className="space-y-2 lg:col-span-3">
          <CaseMap cases={cases} selectedId={selectedId} onSelect={setSelectedId} />
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600" aria-label="Urgency colours">
            {URGENCY_LEGEND.map((l) => (
              <li key={l.label} className="flex items-center gap-1">
                <span className="inline-block h-3 w-3 rounded-full" style={{ background: l.color }} /> {l.label}
              </li>
            ))}
            <li>Bigger circle = more reports</li>
          </ul>
        </div>

        <div className="lg:col-span-2">
          {!loading && cases.length === 0 && !error && (
            <p className="rounded-lg border border-slate-300 bg-white p-4 text-sm text-slate-600">
              No cases match these filters.
            </p>
          )}
          <ul className="max-h-[32rem] space-y-2 overflow-y-auto pr-1">
            {cases.map((c) => (
              <li key={c.id}>
                <button
                  onClick={() => setSelectedId(c.id)}
                  aria-pressed={c.id === selectedId}
                  className={`w-full rounded-lg border bg-white p-3 text-left text-sm ${
                    c.id === selectedId ? "border-blue-600 ring-2 ring-blue-200" : "border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium capitalize">{nice(c.category)}</span>
                    <span className="rounded-full px-2 py-0.5 text-xs font-semibold text-white" style={{ background: urgencyColor(c.urgency_score) }}>
                      {c.urgency_score}
                    </span>
                  </div>
                  <div className="text-slate-600">
                    {STATUS_LABEL[c.status]} · {nice(c.department)} · {c.report_count} report{c.report_count === 1 ? "" : "s"}
                  </div>
                  <div className="text-xs text-slate-500">{c.urgency_reasons.slice(0, 2).join(", ")}</div>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {selectedId && (
        <CaseDetails caseId={selectedId} token={token} onClose={() => setSelectedId(null)} onUnauthorized={expire} />
      )}
    </div>
  );
}
