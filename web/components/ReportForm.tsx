"use client";

import { useEffect, useRef, useState } from "react";
import { ApiRequestError, createReport, getReport, uploadFile } from "../lib/api";
import { categoryLabel } from "../lib/categories";
import { QUALITY_MESSAGES, checkPhotoQuality, type QualityIssue } from "../lib/photoQuality";
import type { AiResultView, Language, ReportResponse } from "../lib/types";
import {
  MAX_PHOTOS,
  MAX_TEXT_LENGTH,
  MAX_VOICE_SECONDS,
  hasErrors,
  validatePhotoFile,
  validateReport,
  validateVoiceBlob,
  type Coords,
  type FieldErrors,
} from "../lib/validation";

const LANGUAGES: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "ur", label: "Urdu (اردو)" },
  { value: "roman_ur", label: "Roman Urdu" },
  { value: "ps", label: "Pashto (پښتو)" },
];

const POLL_EVERY_MS = 3000;
const POLL_TIMES = 10;

type Photo = {
  file: File;
  url: string;
  status: "checking" | "ok" | QualityIssue; // result of the quality check
  acknowledged: boolean; // the citizen chose "Use anyway"
};
type Voice = { blob: Blob; url: string };
type Saved = { response: ReportResponse; ai: AiResultView | null; analysing: boolean };

const secondaryButton =
  "rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50";
const errorText = "mt-2 text-sm text-red-700";

function voiceExtension(mime: string): string {
  if (mime.includes("ogg")) return "ogg";
  if (mime.includes("mp4")) return "m4a";
  if (mime.includes("mpeg")) return "mp3";
  if (mime.includes("wav")) return "wav";
  return "webm";
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export default function ReportForm() {
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<Language>("en");
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [photoProblems, setPhotoProblems] = useState<string[]>([]);
  const [voice, setVoice] = useState<Voice | null>(null);
  const [recording, setRecording] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [coords, setCoords] = useState<Coords | null>(null);
  const [locating, setLocating] = useState(false);
  const [locError, setLocError] = useState<string | null>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const stopTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (stopTimerRef.current) clearTimeout(stopTimerRef.current);
    };
  }, []);

  function clearError(key: keyof FieldErrors) {
    setErrors((old) => ({ ...old, [key]: undefined }));
  }

  // ---------- Photos ----------
  function handlePhotos(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    const room = MAX_PHOTOS - photos.length;
    const accepted: Photo[] = [];
    const problems: string[] = [];

    for (const file of files) {
      const problem = validatePhotoFile(file);
      if (problem) {
        problems.push(`${file.name} ${problem}`);
      } else if (accepted.length >= room) {
        problems.push(`${file.name} was not added. You can add up to ${MAX_PHOTOS} photos.`);
      } else {
        accepted.push({
          file,
          url: URL.createObjectURL(file),
          status: "checking",
          acknowledged: false,
        });
      }
    }

    setPhotos((old) => [...old, ...accepted]);
    setPhotoProblems(problems);
    if (accepted.length > 0) clearError("content");
    e.target.value = "";
    for (const photo of accepted) void runQualityCheck(photo.url, photo.file);
  }

  // Looks at the photo in the browser (too dark, blurry, empty) before anything is uploaded
  async function runQualityCheck(url: string, file: File) {
    const issue = await checkPhotoQuality(file);
    if (!mountedRef.current) return;
    setPhotos((old) => old.map((p) => (p.url === url ? { ...p, status: issue ?? "ok" } : p)));
  }

  function keepPhotoAnyway(url: string) {
    setPhotos((old) => old.map((p) => (p.url === url ? { ...p, acknowledged: true } : p)));
    clearError("photos");
  }

  function removePhoto(index: number) {
    URL.revokeObjectURL(photos[index].url);
    setPhotos(photos.filter((_, i) => i !== index));
    setPhotoProblems([]);
    clearError("photos");
  }

  // ---------- Voice note ----------
  async function startRecording() {
    setVoiceError(null);
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices) {
      setVoiceError("Your browser cannot record audio. Please type your report instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        // "audio/webm;codecs=opus" becomes "audio/webm"
        const mime = (recorder.mimeType || "audio/webm").split(";")[0];
        const blob = new Blob(chunksRef.current, { type: mime });
        const problem = validateVoiceBlob(blob);
        if (problem) {
          setVoiceError(problem);
          return;
        }
        setVoice((old) => {
          if (old) URL.revokeObjectURL(old.url);
          return { blob, url: URL.createObjectURL(blob) };
        });
        clearError("content");
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
      // Stop automatically so a recording cannot run forever
      stopTimerRef.current = setTimeout(stopRecording, MAX_VOICE_SECONDS * 1000);
    } catch {
      setVoiceError("Could not use the microphone. Please allow microphone access and try again.");
    }
  }

  function stopRecording() {
    if (stopTimerRef.current) {
      clearTimeout(stopTimerRef.current);
      stopTimerRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    setRecording(false);
  }

  function removeVoice() {
    if (voice) URL.revokeObjectURL(voice.url);
    setVoice(null);
    setVoiceError(null);
  }

  // ---------- Location ----------
  function getLocation() {
    setLocError(null);
    if (!("geolocation" in navigator)) {
      setLocError("Your browser does not support location.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
        });
        clearError("location");
        setLocating(false);
      },
      (err) => {
        setLocError(
          err.code === err.PERMISSION_DENIED
            ? "Location access was blocked. Please allow location access in your browser and try again."
            : err.code === err.TIMEOUT
            ? "Getting your location took too long. Please try again."
            : "Could not get your location. Please try again."
        );
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }

  // ---------- Submit ----------
  function resetForm() {
    photos.forEach((p) => URL.revokeObjectURL(p.url));
    if (voice) URL.revokeObjectURL(voice.url);
    setText("");
    setPhotos([]);
    setPhotoProblems([]);
    setVoice(null);
    setVoiceError(null);
    setCoords(null);
    setErrors({});
  }

  // After saving, the AI step runs on the server. Ask a few times until it is done.
  async function waitForResult(reportId: string) {
    for (let i = 0; i < POLL_TIMES; i++) {
      await sleep(POLL_EVERY_MS);
      if (!mountedRef.current) return;
      try {
        const latest = await getReport(reportId);
        if (latest.ai_result) {
          setSaved((old) =>
            old && old.response.report.id === reportId
              ? { response: latest, ai: latest.ai_result, analysing: false }
              : old
          );
          return;
        }
      } catch {
        // try again on the next round
      }
    }
    setSaved((old) =>
      old && old.response.report.id === reportId ? { ...old, analysing: false } : old
    );
  }

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submitting) return;
    setSubmitError(null);

    const found = validateReport({
      text,
      photoCount: photos.length,
      hasVoice: voice !== null,
      coords,
      photoStatus: {
        checking: photos.filter((p) => p.status === "checking").length,
        // a problem counts as answered only if the citizen chose "Use anyway"
        // ("could not be opened" photos can never be used)
        flagged: photos.filter(
          (p) =>
            p.status !== "checking" &&
            p.status !== "ok" &&
            !(p.acknowledged && p.status !== "unreadable")
        ).length,
      },
    });
    setErrors(found);
    if (hasErrors(found) || !coords) return;

    setSubmitting(true);
    try {
      const photoUrls: string[] = [];
      for (let i = 0; i < photos.length; i++) {
        setProgress(`Uploading photo ${i + 1} of ${photos.length}...`);
        photoUrls.push(await uploadFile(photos[i].file, "photo", photos[i].file.name));
      }
      let voiceUrl: string | null = null;
      if (voice) {
        setProgress("Uploading voice note...");
        voiceUrl = await uploadFile(voice.blob, "voice", `voice.${voiceExtension(voice.blob.type)}`);
      }

      setProgress("Saving your report...");
      const response = await createReport({
        module: "complaint",
        text: text.trim() || null,
        voice_url: voiceUrl,
        photo_urls: photoUrls,
        lat: coords.lat,
        lng: coords.lng,
        language,
        emergency: null,
      });

      setSaved({ response, ai: response.ai_result, analysing: response.ai_result === null });
      resetForm();
      if (response.ai_result === null) void waitForResult(response.report.id);
    } catch (err) {
      setSubmitError(
        err instanceof ApiRequestError ? err.message : "Something went wrong. Please try again."
      );
    } finally {
      setSubmitting(false);
      setProgress(null);
    }
  }

  const errorList = [errors.content, errors.text, errors.photos, errors.location, submitError].filter(
    (m): m is string => Boolean(m)
  );

  if (saved) {
    return (
      <section className="space-y-4 rounded-xl border border-green-300 bg-green-50 p-6">
        <h2 className="text-lg font-semibold text-green-900">Thank you, your report was saved</h2>
        <p className="text-sm text-green-900">
          Report number: <span className="font-mono">{saved.response.report.id}</span>
        </p>

        {saved.ai ? (
          <div className="rounded-lg bg-white p-4 text-sm text-slate-800">
            <p>
              Our system read this as: <strong>{categoryLabel(saved.ai.category)}</strong>
            </p>
            <p className="mt-1">{saved.ai.summary}</p>
          </div>
        ) : saved.analysing ? (
          <p className="text-sm text-green-900">Reading your report...</p>
        ) : (
          <p className="text-sm text-green-900">
            Your report is saved. The automatic reading is taking longer than usual and will
            appear later.
          </p>
        )}

        <details className="text-xs text-slate-700">
          <summary className="cursor-pointer">Show technical details</summary>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-white p-3">
            {JSON.stringify(saved.response, null, 2)}
          </pre>
        </details>

        <button
          type="button"
          onClick={() => setSaved(null)}
          className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
        >
          Report another problem
        </button>
      </section>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="space-y-6 rounded-xl border border-slate-200 bg-white p-6"
    >
      {errorList.length > 0 && (
        <div role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
          <p className="font-semibold">Please fix the following:</p>
          <ul className="mt-1 list-disc pl-5">
            {errorList.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Description */}
      <div>
        <label htmlFor="text" className="block text-sm font-semibold">
          Description
        </label>
        <textarea
          id="text"
          rows={4}
          value={text}
          maxLength={MAX_TEXT_LENGTH + 200}
          onChange={(e) => {
            setText(e.target.value);
            clearError("text");
            if (e.target.value.trim()) clearError("content");
          }}
          aria-invalid={Boolean(errors.text || errors.content)}
          placeholder="What is the problem and where is it?"
          className={`mt-2 w-full rounded-lg border bg-white p-3 text-slate-900 placeholder:text-slate-400 ${
            errors.text || errors.content ? "border-red-500" : "border-slate-300"
          }`}
        />
        <p className="mt-1 text-xs text-slate-500">
          {text.trim().length} / {MAX_TEXT_LENGTH} characters
        </p>
        {errors.text && <p className={errorText}>{errors.text}</p>}

        <label htmlFor="language" className="mt-3 block text-sm font-semibold">
          Language of your description
        </label>
        <select
          id="language"
          value={language}
          onChange={(e) => setLanguage(e.target.value as Language)}
          className="mt-2 rounded-lg border border-slate-300 bg-white p-2 text-slate-900"
        >
          {LANGUAGES.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
      </div>

      {/* Photos */}
      <div>
        <label htmlFor="photos" className="block text-sm font-semibold">
          Photos (up to {MAX_PHOTOS}, JPG, PNG or WebP, 10 MB each)
        </label>
        <input
          id="photos"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          onChange={handlePhotos}
          disabled={photos.length >= MAX_PHOTOS}
          className="mt-2 block w-full text-sm text-slate-700"
        />
        {photoProblems.length > 0 && (
          <ul role="alert" className="mt-2 list-disc pl-5 text-sm text-red-700">
            {photoProblems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
        {photos.length > 0 && (
          <ul className="mt-3 grid grid-cols-3 gap-3">
            {photos.map((p, i) => (
              <li key={p.url} className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={p.url}
                  alt={`Selected photo ${i + 1}`}
                  className="h-28 w-full rounded-lg object-cover"
                />
                <button
                  type="button"
                  onClick={() => removePhoto(i)}
                  className="absolute top-1 right-1 rounded bg-white/90 px-2 text-xs font-semibold text-red-700"
                >
                  Remove
                </button>
                {p.status === "checking" && (
                  <p className="mt-1 text-xs text-slate-500">Checking photo...</p>
                )}
                {p.status !== "checking" && p.status !== "ok" && !p.acknowledged && (
                  <div role="alert" className="mt-1 rounded bg-amber-50 p-2 text-xs text-amber-900">
                    <p>{QUALITY_MESSAGES[p.status]}</p>
                    {p.status !== "unreadable" && (
                      <>
                        <p className="mt-1">
                          Please retake it, or use it if the problem is hard to photograph.
                        </p>
                        <button
                          type="button"
                          onClick={() => keepPhotoAnyway(p.url)}
                          className="mt-1 font-semibold underline"
                        >
                          Use anyway
                        </button>
                      </>
                    )}
                  </div>
                )}
                {p.status !== "checking" && p.status !== "ok" && p.acknowledged && (
                  <p className="mt-1 text-xs text-slate-500">Used anyway</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Voice note */}
      <div>
        <p className="text-sm font-semibold">Voice note (up to {MAX_VOICE_SECONDS / 60} minutes)</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {!recording ? (
            <button type="button" onClick={startRecording} className={secondaryButton}>
              {voice ? "Record again" : "Start recording"}
            </button>
          ) : (
            <button
              type="button"
              onClick={stopRecording}
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
            >
              Stop recording
            </button>
          )}
          {recording && <span className="text-sm text-red-700">Recording...</span>}
          {voice && !recording && (
            <button type="button" onClick={removeVoice} className={secondaryButton}>
              Delete voice note
            </button>
          )}
        </div>
        {voice && !recording && <audio controls src={voice.url} className="mt-3 w-full" />}
        {voiceError && (
          <p role="alert" className={errorText}>
            {voiceError}
          </p>
        )}
      </div>

      {/* Location */}
      <div>
        <p className="text-sm font-semibold">Location</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <button type="button" onClick={getLocation} disabled={locating} className={secondaryButton}>
            {locating ? "Getting location..." : coords ? "Update my location" : "Use my current location"}
          </button>
          {coords && (
            <span className="text-sm text-slate-700">
              {coords.lat}, {coords.lng}
            </span>
          )}
        </div>
        {locError && <p className={errorText}>{locError}</p>}
        {errors.location && <p className={errorText}>{errors.location}</p>}
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="w-full rounded-lg bg-blue-700 px-4 py-3 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
      >
        {submitting ? progress ?? "Submitting..." : "Submit report"}
      </button>
    </form>
  );
}
