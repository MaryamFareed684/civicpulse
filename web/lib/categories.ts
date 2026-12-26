// Readable names for the complaint categories in contracts.md
export const CATEGORY_LABELS: Record<string, string> = {
  road_damage: "Road damage",
  streetlight: "Streetlight or electric pole",
  garbage: "Garbage",
  water_leak: "Water leak",
  sewerage: "Sewerage",
  public_facility: "Public facility",
  environment: "Environment",
  other: "Other",
};

export function categoryLabel(category: string): string {
  return CATEGORY_LABELS[category] ?? category;
}
