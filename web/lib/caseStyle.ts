// Colours and labels shared by the dashboard's map, list and details.
import type { CaseStatus } from "./officerApi";

// Red is the most urgent. The score is 0-100 (computed in api/cases/intelligence.py).
export function urgencyColor(score: number): string {
  if (score >= 70) return "#dc2626";
  if (score >= 50) return "#f97316";
  if (score >= 30) return "#eab308";
  return "#16a34a";
}

export const URGENCY_LEGEND = [
  { label: "70 and above", color: urgencyColor(70) },
  { label: "50 to 69", color: urgencyColor(50) },
  { label: "30 to 49", color: urgencyColor(30) },
  { label: "below 30", color: urgencyColor(0) },
];

export const STATUS_LABEL: Record<CaseStatus, string> = {
  reported: "Reported",
  verified: "Verified",
  assigned: "Assigned",
  in_progress: "In progress",
  resolved: "Resolved",
  rejected: "Rejected",
};

export function nice(value: string | null): string {
  return value ? value.replace(/_/g, " ") : "none";
}

// Allowed values from contracts.md section 2
export const MODULES = ["complaint", "emergency"];
export const STATUSES = Object.keys(STATUS_LABEL);
export const DEPARTMENTS = [
  "roads", "sanitation", "water", "electricity", "sewerage", "environment", "disaster_management", "other",
];
export const CATEGORIES = [
  "road_damage", "streetlight", "garbage", "water_leak", "sewerage", "public_facility", "environment", "other",
  "rescue_stranded", "medical", "food_water", "shelter", "road_blocked",
];
