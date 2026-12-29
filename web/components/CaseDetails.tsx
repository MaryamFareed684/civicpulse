"use client";

import { useEffect, useState } from "react";
import { ApiRequestError } from "../lib/api";
import { getCaseDetail, type CaseDetail } from "../lib/casesApi";
import { nice, STATUS_LABEL, urgencyColor } from "../lib/caseStyle";

interface Props {
  caseId: string;
  token: string | null;
  onClose: () => void;
  onUnauthorized: () => void;
}

type State = { id: string; detail: CaseDetail | null; error: string | null };

function when(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function CaseDetails({ caseId, token, onClose, onUnauthorized }: Props) {
  const [state, setState] = useState<State | null>(null);

  useEffect(() => {
    let cancelled = false;
    getCaseDetail(caseId, token)
      .then((detail) => {
        if (!cancelled) setState({ id: caseId, detail, error: null });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiRequestError && err.status === 401) return onUnauthorized();
        setState({
          id: caseId,
          detail: null,
          error: err instanceof ApiRequestError ? err.message : "Could not load this case.",
        });
      });
    return () => {
      cancelled = true;
    };
  }, [caseId, token, onUnauthorized]);

  const current = state && state.id === caseId ? state : null;
  const detail = current?.detail ?? null;
  const c = detail?.case;

  return (
    <section aria-label="Case details" className="space-y-4 rounded-lg border border-slate-300 bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-semibold">{c ? `${nice(c.category)} case` : "Case details"}</h2>
        <button className="text-sm underline" onClick={onClose}>
          Close
        </button>
      </div>

      {!current && <p className="text-sm text-slate-600">Loading...</p>}
      {current?.error && <p role="alert" className="text-sm text-red-600">{current.error}</p>}

      {detail && c && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="rounded-full px-3 py-1 font-semibold text-white" style={{ background: urgencyColor(c.urgency_score) }}>
              Urgency {c.urgency_score}
            </span>
            <span className="rounded-full bg-slate-200 px-3 py-1 font-medium">{STATUS_LABEL[c.status]}</span>
            <span className="text-slate-600">
              {c.report_count} report{c.report_count === 1 ? "" : "s"} · {c.module}
            </span>
          </div>

          <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="font-medium">Why this urgency</dt>
              <dd className="text-slate-600">{c.urgency_reasons.join(", ") || "none"}</dd>
            </div>
            <div>
              <dt className="font-medium">Department</dt>
              <dd className="text-slate-600">
                {nice(c.department)}
                {c.department_reason ? `: ${c.department_reason}` : ""}
              </dd>
            </div>
            <div>
              <dt className="font-medium">Place</dt>
              <dd className="text-slate-600">{c.lat.toFixed(5)}, {c.lng.toFixed(5)}</dd>
            </div>
            <div>
              <dt className="font-medium">Assigned to</dt>
              <dd className="break-all text-slate-600">{c.assigned_to ?? "nobody yet"}</dd>
            </div>
            <div>
              <dt className="font-medium">First reported</dt>
              <dd className="text-slate-600">{when(c.created_at)}</dd>
            </div>
            <div>
              <dt className="font-medium">Last change</dt>
              <dd className="text-slate-600">{when(c.updated_at)}</dd>
            </div>
          </dl>

          <div className="space-y-2">
            <h3 className="font-medium">Reports in this case</h3>
            {detail.reports.length === 0 && <p className="text-sm text-slate-600">No reports are stored for this case.</p>}
            <ul className="space-y-2">
              {detail.reports.map(({ report, ai_result }) => (
                <li key={report.id} className="rounded-md border border-slate-200 p-3 text-sm">
                  <p>{report.text ?? "(no text)"}</p>
                  <p className="mt-1 text-xs text-slate-600">
                    {report.language} · {when(report.created_at)}
                    {ai_result
                      ? ` · AI: ${nice(ai_result.category)}, severity ${ai_result.severity}, confidence ${Math.round(ai_result.confidence * 100)}%`
                      : " · no AI result yet"}
                    {ai_result?.needs_human_review ? " · needs human review" : ""}
                  </p>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-2">
            <h3 className="font-medium">History</h3>
            {detail.events.length === 0 && <p className="text-sm text-slate-600">No status changes yet.</p>}
            <ol className="space-y-1 text-sm">
              {detail.events.map((e) => (
                <li key={e.id}>
                  {STATUS_LABEL[e.from_status]} → <strong>{STATUS_LABEL[e.to_status]}</strong> by {e.actor_role},{" "}
                  <span className="text-slate-600">{when(e.created_at)}{e.note ? ` · ${e.note}` : ""}</span>
                </li>
              ))}
            </ol>
          </div>
        </>
      )}
    </section>
  );
}
