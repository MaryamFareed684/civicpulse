"use client";

import { useRef, useState } from "react";
import type { Language, ReportDraft } from "../lib/types";

const MAX_PHOTOS = 5;

const LANGUAGES: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "ur", label: "Urdu (اردو)" },
  { value: "roman_ur", label: "Roman Urdu" },
  { value: "ps", label: "Pashto (پښتو)" },
];

type Photo = { file: File; url: string };
type Voice = { blob: Blob; url: string };
type Coords = { lat: number; lng: number };

const secondaryButton =
  "rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50";

export default function ReportForm() {
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<Language>("en");
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [voice, setVoice] = useState<Voice | null>(null);
  const [recording, setRecording] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [coords, setCoords] = useState<Coords | null>(null);
  const [locating, setLocating] = useState(false);
  const [locError, setLocError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [draft, setDraft] = useState<ReportDraft | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  // ---------- Photos ----------
  function handlePhotos(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    const room = MAX_PHOTOS - photos.length;
    const added = files.slice(0, room).map((file) => ({
      file,
      url: URL.createObjectURL(file),
    }));
    setPhotos([...photos, ...added]);
    e.target.value = "";
  }

  function removePhoto(index: number) {
    URL.revokeObjectURL(photos[index].url);
    setPhotos(photos.filter((_, i) => i !== index));
  }

  // ---------- Voice note ----------
  async function startRecording() {
    setVoiceError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        setVoice((old) => {
          if (old) URL.revokeObjectURL(old.url);
          return { blob, url: URL.createObjectURL(blob) };
        });
        stream.getTracks().forEach((t) => t.stop());
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
    } catch {
      setVoiceError(
        "Could not use the microphone. Please allow microphone access and try again."
      );
    }
  }

  function stopRecording() {
    recorderRef.current?.stop();
    setRecording(false);
  }

  function removeVoice() {
    if (voice) URL.revokeObjectURL(voice.url);
    setVoice(null);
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
        setLocating(false);
      },
      () => {
        setLocError(
          "Could not get your location. Please allow location access and try again."
        );
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }

  // ---------- Submit (nothing is saved yet) ----------
  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);

    if (!text.trim() && photos.length === 0 && !voice) {
      setFormError("Please add a description, a photo, or a voice note.");
      return;
    }
    if (!coords) {
      setFormError("Please share the location of the problem.");
      return;
    }

    setDraft({
      id: crypto.randomUUID(),
      module: "complaint",
      reporter_id: "00000000-0000-0000-0000-000000000000", // placeholder until login exists
      text: text.trim() || null,
      voice_url: voice ? "pending-upload/voice-note" : null,
      photo_urls: photos.map((p) => `pending-upload/${p.file.name}`),
      lat: coords.lat,
      lng: coords.lng,
      language,
      emergency: null,
      created_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    });
  }

  return (
    <div className="space-y-8">
      <form
        onSubmit={handleSubmit}
        className="space-y-6 rounded-xl border border-slate-200 bg-white p-6"
      >
        {/* Description */}
        <div>
          <label htmlFor="text" className="block text-sm font-semibold">
            Description
          </label>
          <textarea
            id="text"
            rows={4}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="What is the problem and where is it?"
            className="mt-2 w-full rounded-lg border border-slate-300 bg-white p-3 text-slate-900 placeholder:text-slate-400"
          />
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
            Photos (up to {MAX_PHOTOS})
          </label>
          <input
            id="photos"
            type="file"
            accept="image/*"
            multiple
            onChange={handlePhotos}
            disabled={photos.length >= MAX_PHOTOS}
            className="mt-2 block w-full text-sm text-slate-700"
          />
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
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Voice note */}
        <div>
          <p className="text-sm font-semibold">Voice note</p>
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
            {recording && (
              <span className="text-sm text-red-700">Recording...</span>
            )}
            {voice && !recording && (
              <button type="button" onClick={removeVoice} className={secondaryButton}>
                Delete voice note
              </button>
            )}
          </div>
          {voice && !recording && (
            <audio controls src={voice.url} className="mt-3 w-full" />
          )}
          {voiceError && (
            <p className="mt-2 text-sm text-red-700">{voiceError}</p>
          )}
        </div>

        {/* Location */}
        <div>
          <p className="text-sm font-semibold">Location</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={getLocation}
              disabled={locating}
              className={secondaryButton}
            >
              {locating
                ? "Getting location..."
                : coords
                ? "Update my location"
                : "Use my current location"}
            </button>
            {coords && (
              <span className="text-sm text-slate-700">
                {coords.lat}, {coords.lng}
              </span>
            )}
          </div>
          {locError && <p className="mt-2 text-sm text-red-700">{locError}</p>}
        </div>

        {formError && (
          <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
            {formError}
          </p>
        )}

        <button
          type="submit"
          className="w-full rounded-lg bg-blue-700 px-4 py-3 font-semibold text-white hover:bg-blue-800"
        >
          Submit report
        </button>
      </form>

      {draft && (
        <section className="rounded-xl border border-amber-300 bg-amber-50 p-4">
          <h2 className="font-semibold text-amber-900">
            Draft report (not saved yet)
          </h2>
          <p className="mt-1 text-sm text-amber-900">
            This is the data the form will send once saving is connected. It
            follows the Report format in contracts.md.
          </p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-white p-3 text-xs text-slate-800">
            {JSON.stringify(draft, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}