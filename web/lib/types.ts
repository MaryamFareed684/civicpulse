export type Language = "en" | "ur" | "roman_ur" | "ps";
export type ReportModule = "complaint" | "emergency";

export type EmergencyDetails = {
  people_count: number | null;
  needs: string[];
  vulnerable: string[];
};

// Matches section 3 (Report) of docs/contracts/contracts.md
export type ReportDraft = {
  id: string;
  module: ReportModule;
  reporter_id: string;
  text: string | null;
  voice_url: string | null;
  photo_urls: string[];
  lat: number;
  lng: number;
  language: Language;
  emergency: EmergencyDetails | null;
  created_at: string;
};

// A report as the API returns it after saving
export type SavedReport = ReportDraft;

// What the form sends to POST /reports. The server sets id, reporter_id and created_at.
export type ReportCreate = {
  module: ReportModule;
  text: string | null;
  voice_url: string | null;
  photo_urls: string[];
  lat: number;
  lng: number;
  language: Language;
  emergency: EmergencyDetails | null;
};

// What a citizen is allowed to see of the AI result
export type AiResultView = {
  report_id: string;
  category: string;
  summary: string;
};

export type ReportResponse = {
  report: SavedReport;
  ai_result: AiResultView | null;
};
